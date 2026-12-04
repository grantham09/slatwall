"""Viewer discovery errors and a real browser-server message round trip."""
import http.client
import importlib.util
from contextlib import redirect_stdout
from io import StringIO
import os
from tempfile import TemporaryDirectory
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from cad_viewer import ViewerConnectionError, show_cad


class ViewerConnectionTests(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop('OCP_PORT', None)
        self.viewer = SimpleNamespace(
            get_port=Mock(return_value=3939), get_host=Mock(return_value='127.0.0.1'),
            find_and_set_port=Mock(), set_port=Mock(),
            Camera=SimpleNamespace(RESET='reset'), show=Mock(return_value='shown'))
        importer = patch('cad_viewer.import_module', return_value=self.viewer)
        self.importer = importer.start()
        self.addCleanup(importer.stop)
        connection = patch('cad_viewer.create_connection')
        self.connection = connection.start()
        self.addCleanup(connection.stop)

    def test_missing_extra_has_install_and_server_instructions(self):
        self.importer.side_effect = ImportError('ocp_vscode')
        with self.assertRaisesRegex(ViewerConnectionError, 'uv sync --extra viewer'):
            show_cad('shape')

    def test_no_port_never_calls_the_sdk_with_none(self):
        self.viewer.get_port.return_value = None
        with self.assertRaisesRegex(ViewerConnectionError, 'python -m ocp_viewer'):
            show_cad('shape')
        self.connection.assert_not_called()
        self.viewer.show.assert_not_called()

    def test_discovery_failure_is_actionable(self):
        self.viewer.get_port.side_effect = RuntimeError('viewer registry unavailable')
        with self.assertRaisesRegex(ViewerConnectionError, 'Could not discover'):
            show_cad('shape')
        self.viewer.show.assert_not_called()

    def test_a_cached_missing_port_is_rediscovered_after_server_start(self):
        self.viewer.get_port.side_effect = [None, 3939]
        show_cad('shape')
        self.viewer.find_and_set_port.assert_called_once()
        self.viewer.show.assert_called_once_with('shape', port=3939, reset_camera='reset')

    def test_invalid_environment_port_is_rejected(self):
        for value in ('None', 'bad', '0', '65536'):
            with self.subTest(value=value), patch.dict(os.environ, {'OCP_PORT': value}):
                with self.assertRaisesRegex(ViewerConnectionError, '1 to 65535'):
                    show_cad('shape')
        self.viewer.get_port.assert_not_called()
        self.viewer.show.assert_not_called()

    def test_explicit_port_takes_precedence_over_environment(self):
        with patch.dict(os.environ, {'OCP_PORT': '3940'}):
            show_cad('shape', port=3941)
        self.connection.assert_called_once_with(('127.0.0.1', 3941), timeout=1)
        self.viewer.get_port.assert_not_called()

    def test_configured_port_is_pinned_and_camera_fits_the_model(self):
        with patch.dict(os.environ, {'OCP_PORT': '3940'}):
            result = show_cad('shape', names=['Part'])
        self.assertEqual(result, 'shown')
        self.viewer.set_port.assert_called_once_with(3940, host='127.0.0.1')
        self.viewer.show.assert_called_once_with('shape', port=3940, reset_camera='reset', names=['Part'])

    def test_discovered_port_and_explicit_camera_are_preserved(self):
        show_cad('shape', reset_camera='keep')
        self.viewer.get_port.assert_called_once()
        self.viewer.show.assert_called_once_with('shape', port=3939, reset_camera='keep')

    def test_stopped_viewer_gives_start_instructions(self):
        self.connection.side_effect = ConnectionRefusedError()
        with self.assertRaisesRegex(ViewerConnectionError, '127.0.0.1:3939'):
            show_cad('shape')
        self.viewer.show.assert_not_called()

    def test_model_errors_are_not_reported_as_connection_errors(self):
        self.viewer.show.side_effect = ValueError('invalid CAD object')
        with self.assertRaisesRegex(ValueError, 'invalid CAD object'):
            show_cad('shape')


@unittest.skipUnless(importlib.util.find_spec('ocp_viewer'), 'Run with --extra viewer for the browser round trip')
class BrowserViewerTests(unittest.TestCase):
    def test_model_reaches_the_real_standalone_server(self):
        from build123d import Box
        from ocp_viewer.server import create_server
        from websockets.sync.client import connect

        viewer, server = create_server({'host': '127.0.0.1', 'port': 0})
        port = server.socket.getsockname()[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            connection = http.client.HTTPConnection('127.0.0.1', port, timeout=2)
            connection.request('GET', '/viewer')
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            self.assertIn(b'ocp-viewer-core', response.read())
            connection.close()
            with connect(f'ws://127.0.0.1:{port}', proxy=None, max_size=None) as browser:
                browser.send('L:Regression test browser')
                deadline = time.monotonic()+2
                while viewer.browser is None and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertIsNotNone(viewer.browser)
                with patch.dict(os.environ, {'OCP_PORT': str(port)}):
                    show_cad(Box(1, 2, 3), names=['Viewer regression box'])
                for _ in range(5):
                    message = browser.recv(timeout=3)
                    if 'Viewer regression box' in message:
                        break
                else:
                    self.fail('The model was not delivered to the browser connection')
                # Exercise the user's actual --view path, including STEP
                # import and real wallet tessellation, through this server.
                import parametric_wallet
                with TemporaryDirectory() as directory, redirect_stdout(StringIO()), \
                     patch.dict(os.environ, {'OCP_PORT': str(port)}):
                    parametric_wallet.main(['--cards', '3', '--output', directory, '--view'])
                for _ in range(5):
                    if 'Native wallet - print' in browser.recv(timeout=3):
                        break
                else:
                    self.fail('The actual wallet command did not reach the viewer')
        finally:
            server.shutdown()
            thread.join(timeout=2)
