"""Connect exported CAD models to either the browser or VS Code OCP viewer."""
from importlib import import_module
import os
from socket import create_connection


class ViewerConnectionError(RuntimeError):
    """The optional viewer is missing or has not been started."""


START_VIEWER = (
    'In PyCharm or a terminal, start the browser viewer in another terminal:\n'
    '  uv run --extra viewer python -m ocp_viewer\n'
    'Open http://127.0.0.1:3939 in your browser and leave that terminal running.\n'
    'In VS Code, open the OCP CAD Viewer extension panel instead.\n'
    'Then rerun the model command with --view.'
)


def show_cad(*objects, **options):
    """Check the connection before the SDK can construct a ws://...:None URL.

    Both viewers speak the same protocol. Discovery still honors the normal
    viewer registry, and OCP_PORT selects a port explicitly on either machine.
    """
    try:
        viewer = import_module('ocp_vscode')
    except ImportError as exc:
        raise ViewerConnectionError(
            'Viewer support is not installed. Run uv sync --extra viewer.\n'+START_VIEWER
        ) from exc
    port = options.pop('port', None)
    if port is None:
        port = os.environ.get('OCP_PORT')
    if port is None:
        try:
            port = viewer.get_port()
            if port is None:
                # PyCharm's Python console can keep a failed discovery cached
                # after the user starts the server. Retry the public discovery
                # API so rerunning the model in that console can recover.
                viewer.find_and_set_port()
                port = viewer.get_port()
        except (OSError, RuntimeError, ValueError) as exc:
            raise ViewerConnectionError(f'Could not discover the OCP viewer: {exc}\n'+START_VIEWER) from exc
    if port is None:
        raise ViewerConnectionError('No running OCP viewer was found.\n'+START_VIEWER)
    try:
        if isinstance(port, bool):
            raise ValueError
        port = int(port)
        if not 1 <= port <= 65535:
            raise ValueError
    except (TypeError, ValueError) as exc:
        raise ViewerConnectionError('The viewer port (OCP_PORT) must be an integer from 1 to 65535.') from exc
    host = viewer.get_host()
    try:
        with create_connection((host, port), timeout=1):
            pass
    except OSError as exc:
        raise ViewerConnectionError(f'No OCP viewer is listening at {host}:{port}.\n'+START_VIEWER) from exc
    viewer.set_port(port, host=host)
    options.setdefault('reset_camera', viewer.Camera.RESET)
    return viewer.show(*objects, port=port, **options)
