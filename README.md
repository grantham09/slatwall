# Parametric CAD models

Build123d mounting plates, magnetic money clips, and parametric card wallets.
Dependencies and Python environments are managed with [uv](https://docs.astral.sh/uv/).

## Setup with uv

```sh
uv sync --locked
uv run parametric_wallet.py --cards 6 --clip mixed
uv run python -m unittest discover -s tests -v
```

The project uses Python 3.12 for the native CAD wheels, selected through
`.python-version`. uv can download that interpreter if needed and creates
the local `.venv` automatically.
`pyproject.toml` declares the CAD and mesh dependencies; `uv.lock` pins their
resolved versions. Run commands from the repository root.

The requirements files remain available for older pip-based setup scripts.

## Viewer setup: PyCharm and VS Code

Install the viewer tools on each computer:

```sh
uv sync --locked --extra viewer
```

### PyCharm / Linux / other terminals

Start the standalone viewer in a terminal and leave it running:

```sh
uv run --extra viewer python -m ocp_viewer
```

Open **http://127.0.0.1:3939** in a browser on that computer. Then, in a second
terminal in the repository, run the model:

```sh
uv run --extra viewer parametric_wallet.py --cards 6 --clip mixed --view
```

For a PyCharm Run Configuration, select the project's `.venv/bin/python`
interpreter, use the repository as the working directory, and pass
`--cards 6 --clip mixed --view` as script arguments to `parametric_wallet.py`.
Keep the browser page open and the viewer server running while using it.

### VS Code

Install/update the **OCP CAD Viewer** extension and open its viewer panel
before running the same model command with `--view`. The extension supplies
the viewer server on that computer; a standalone server is optional.

Both setups use the same model scripts. Start the viewer on the same computer
as the Python process. For a different port, start the standalone server with
`--port 3940`, open that browser URL, and set `OCP_PORT=3940` for the model
process (or in PyCharm's environment variables).

If no viewer is running, the scripts preserve the exports and report how to
start one. The camera is reset to fit the model when it is shown. The viewer
connection regression tests include an actual standalone-server round trip:

```sh
uv run --extra viewer python -m unittest discover -s tests -p test_cad_viewer.py -v
```

## Parametric mounting plate

A build123d plate with a downward top hook, a rounded upward lower catch,
and a release tab. All dimensions describe the part itself, in mm.
No slot height, depth, pitch, or internal wall profile is assumed.

## Parameters

| Parameter | Default | Meaning |
| --- | ---: | --- |
| width | 80 | Plate width, X |
| height | 70 | Plate body height, Z; excludes release tab |
| plate_thickness | 4 | Plate thickness, Y |
| hook_spacing | 36.5 | Clear vertical gap from top of lower straight arm to underside of upper straight arm; excludes both returns |
| hook_width | 36 | Upper hook width across X |
| hook_thickness | 2.4 | Upper arm and return thickness; also sets rounded catch depth behind its lip gap |
| hook_drop | 4 | Downward return below underside of upper straight arm |
| lip_thickness | 1.5 | Clear gap behind plate to inside of upper return; also locates lower curve's inner shoulder |
| snap_width | 16 | Lower catch and tongue width across X |
| snap_thickness | 1.8 | Lower straight arm and flexible tongue thickness |
| snap_length | 28 | Vertical distance from top of lower arm to tongue root |
| snap_peak | 1.2 | Rounded crown height above top of lower straight arm |
| release_gap | 1 | Clearance on each side of tongue |
| release_tab_length | 0 | Extension below plate; zero leaves tab flush, with grip present |
| release_grip_radius | 2 | Rounded finger crossbar radius |

`hook_spacing` is **not centre-to-centre**. For example, the 36.5 mm gap does
not include either arm's thickness, the 4 mm downward return, or the 1.2 mm
upward crown. Changing either return leaves that gap unchanged. The two
straight arms together are centred vertically on the plate.

`lip_thickness` is the actual gap in the model, with no hidden fit allowance.
Add any desired printing allowance to this value yourself. The lower catch's
rear projection is derived as `lip_thickness + hook_thickness`; its rounded
Bezier shoulders scale with that depth and `snap_peak`.

## Run and export

```sh
uv sync
uv run slatwall_plate.py
uv run python -m unittest discover -s tests -v
```

Exports `output/slatwall_plate.step` and `.stl`.

## OCP CAD Viewer

Use the browser or VS Code viewer described above, with its optional tools:

```sh
uv sync --extra viewer
```

Run `uv run --extra viewer view_plate.py`. Its `PlateParameters(...)` call
lists all editable parameters. The viewer is optional for export and tests.

## Combine with another model

```python
from slatwall_plate import PlateParameters, make_plate

plate = make_plate(PlateParameters(hook_spacing=36.5, snap_peak=1.2))
# combined = plate + accessory
```

X runs across the plate, Z points up, and Y points away from its back.
The plate back is Y=0, front mating face is Y=plate_thickness, and hooks
project into negative Y. Keep the flexible tongue and its front travel clear;
do not bridge its relief slots with the accessory.

## Release and printing

With `release_tab_length=0`, the tab ends flush with the plate bottom and
retains its rounded grip on the front. Increase it to extend the tab below
the plate (for example, `release_tab_length=12`). Pull its rounded crossbar outward (+Y) to flex the lower catch clear,
then tilt the bottom away and lift the top hook off. Leave access to the tab
when adding an accessory. The grip stays within the tongue width, so it does not bridge the side
relief gaps, including when tab length is zero.

For PLA on your Bambu A1, test the fit and release before adding a large
accessory. Check layer orientation at the tongue root and keep support scars
off the hook surfaces. Reduce `snap_peak` or adjust tongue thickness/length
if the snap needs excessive force. CAD checks verify solid geometry, not
release force, fatigue, load capacity, or compatibility with a particular wall.

## Articulated magnetic money clip

```sh
uv run magnetic_money_clip.py
uv run --extra viewer magnetic_money_clip.py --view
uv run --extra viewer magnetic_money_clip.py --view --view-state closed
uv run --extra viewer magnetic_money_clip.py --view --view-state cash
```

Viewing works with either the browser server or the VS Code extension above.
The clip now has a **61.8 mm reach**, about 1.5 times the previous 41.2 mm,
and **two rows of four 10 × 5 × 2 mm bar magnets per jaw** (16 magnets total).
Both plates are now **37 mm wide**, with both hinge spans widened to match.
The bars are parallel; row centres are at 27 and 49 mm, with 9 mm spacing
across the width. All pockets load from the money-facing side, including
from the top of the flat closing plate. The wallet-facing back stays smooth.

The jaws are **parallel**, with no inward cant. A **second captive hinge at
12 mm from the original pivot** divides the bottom jaw into a short root link
and a magnet-bearing closing plate. Together, the two joints let the closing
plate lie parallel against different money thicknesses. The extra hinge is
before the magnet pockets; adding joints between the current pocket rows
would require more space and reduce the uninterrupted clamping area.

The `cash` viewer state shows a 15-degree root rotation and the opposite
rotation at the second joint: about **3.0 mm of parallel clearance** for money.
It is an inspection STEP of the three articulated pieces without caps, not
a printing orientation. The `closed` state shows the empty assembly with
all 16 caps installed.

Jaw thickness is **3.4 mm**: a 2 mm magnet, 0.8 mm flat protective
back skin, a uniform 0.4 mm cap and 0.2 mm total installation clearance.
Each magnet has its own pointed snap cap (20.3 × 7.65 mm overall), with
0.9 mm walls, 0.8 mm split slots and 0.10 mm snap interference per side.
The **whole flat cover is 0.4 mm thick**, including its outer flange;
there is no thick raised rim, rectangular stop or separate spacer in the
magnet cavity. The insert is **2.4 mm tall overall**, with the same tab wall
thickness. Its **0.4 mm deep seat** holds the outer surface flush with the
plate. A continuous flat pocket floor holds the magnet near the thin cover,
with 0.1 mm clearance at each face. Print these inserts with the updated
plates: old 0.8 mm seats and old snap-groove positions do not give this fit.
The thinner face needs a physical strength check; magnetic pull has not
been measured.
The 10.3 × 5.3 mm skirt interior allows installation clearance. Trial-fit one
cap before assembling all 16; no glue is required for magnet retention.

Exports into `output/`:

- `money_clip_print_in_place.stl` and `.step`: three captive articulated
  pieces plus 16 loose caps, all in their printing positions.
- `money_clip_magnet_cap.stl` and `.step`: one spare cap.
- `money_clip_closed.step`: assembled empty clip with caps installed.
- `money_clip_cash.step`: parallel-jaw articulation example without caps.

Print the main STL **as oriented**: the wallet jaw upright at 90 degrees,
root link and closing plate flat, caps flange-down with split skirts up.
The primary hinge retains its 2.4 mm printed axle. The second hinge fits
within the plate thickness: 3.4 mm barrel diameter, **1.2 mm printed axle**,
1.8 mm bore and **0.8 mm bearing walls**. Both joints have 0.30 mm radial
and 0.35 mm axial clearances. The smaller axle must be physically tested
for strength and cycling before wallet use; CAD does not establish durability.

Pointed pocket roofs close at 45 degrees on the upright jaw. Its lower
body edge has four slopes about 42 degrees from vertical, eliminating the
old flat underside ledges. The curved hinge transition and flat bed lands
remain. Caps print flat with gradual ridges below 45 degrees. Horizontal
hinge bores/pins and the flat plate's pocket roofs still contain short bridges:
inspect those in the slicer and keep supports and brim out of hinge gaps,
snap grooves and cap slots. A brim can help the upright jaw. Support-free
printing has not been physically verified.

After cooling, gently free both hinges. Confirm magnet polarity before
pressing each cap flush from the money-facing side. Attraction loads these
caps outward, so test pull-out retention with the actual magnets before
attaching the back to a wallet. Wallet attachment hardware is not included.
Printed snap force, grip strength and fatigue life all need physical testing.

Geometry tests check separate valid solids, both hinges' sampled motion,
parallel cash configurations, bed contact, pocket/cap fit, mechanical cap
capture, printable wall thickness, flush seating, and roof slopes.

Both plates have 0.6 mm rounded outer face rims in addition to their 3 mm
outline corners. The rims are rounded before pocket cuts and hinge assembly,
so cap seats, articulation clearances and underside support slopes stay intact.

The bottom closing plate has three shallow fingertip bowls on its money-facing
surface: one centred on each long side and one on the free end. Each is
9 mm wide, reaches 1.8 mm inward, and is at most 1 mm deep. They give a
fingertip or nail purchase between the plates without changing the wallet
jaw, hinge geometry or magnet pockets. The recess floors retain at least
2.4 mm of plate thickness.

## Cascade wallet with recessed clip

The supplied `Cascade card wallet V3 - no money clip.stl` is kept unchanged
at `assets/cascade_card_wallet_v3_no_clip.stl`. The ready-to-print merged
model is [models/cascade_wallet_with_clip_print.stl](models/cascade_wallet_with_clip_print.stl).

![Closed wallet with recessed clip](docs/cascade_wallet_closed.png)

The clip attaches to the **+Y back face, opposite the card lever**. Its fixed
plate is fused into the shell, with the old wall cut out of the magnet seats
and a clearance recess around the primary hinge. The original card-facing
back-wall boundary at **Y=9.4 mm** is preserved: newly added material does
not enter the card cavity. The original card-lifting mechanism is retained
as a separate, unchanged part. The small rear bulge of the clip's root web
is trimmed flush with that boundary.

The fixed money-facing surface is **0.9 mm beyond the original back**.
With the empty clip closed, it extends **4.3 mm beyond the original back**;
the complete closed assembly is approximately **60 × 20.2 × 106.5 mm**.
The fixed plate's two side rims and top rim now curve down into the original
wallet wall, so those outer edges meet the wall surface. Only the perimeter
is blended; the 0.8 mm backing remains intact behind the magnet pockets.
Both plates are 3.4 mm thick, with the same caps and pocket depths as before.
Magnet regions remain about 0.9–1.4 mm proud of the surrounding back,
depending on the original ribs; this does not make the entire fixed plate
face flush. The empty closed
clip's maximum protrusion is 4.3 mm.

The side blends occupy up to 0.7 mm of the rim and the top blend up to
1.5 mm. These widths shrink automatically if needed to preserve at least
0.35 mm of full-height material outside the cap-seat outlines. The existing
wallet wall supports the blends. Deeper recessing at the magnet areas would
require thinner pocket floors or thinner magnets.

![Actual side-edge section before and after thinning the backing](docs/wallet_edge_blend_section.png)
The back wall is only 2–2.5 mm thick, so recessing farther with the current
clip would intrude into the card/mechanism space. About 1,653 mm³ of old
shell material is removed, primarily from magnet pockets and hinge clearance.

Import the print STL **as one assembly and keep every part's relative
position**. The wallet stays upright, the moving clip pieces lie flat, and
16 caps are laid beside it. All 20 connected components start on the bed;
the footprint is approximately 60 × 196 mm. Do not auto-arrange the wallet
mechanism or the moving clip parts separately. Preserve the original
print-in-place gaps; inspect the slicer before printing and avoid support
material inside the card mechanism, clip hinges, or snap grooves.

To regenerate or test the merge:

```sh
uv sync
uv run merge_wallet_clip.py
uv run --extra viewer merge_wallet_clip.py --view
uv run --extra viewer merge_wallet_clip.py --view --view-state closed
uv run python -m unittest discover -s tests -p test_wallet_merge.py -v
```

Use the browser server or VS Code extension described in Viewer setup.
`--view` rebuilds and displays the exported
print STL; `--view --view-state closed` displays the closed inspection STL.
The viewer loads a mesh reference, so it shows the actual exported result
without converting every triangle to an editable CAD face.

This is a measured fit for this exact source STL. The script checks its hash
and dimensions; a different wallet version requires new measurements.
The uv project includes the mesh dependencies used by both wallet mergers.
Mesh booleans join only the fixed clip to the shell. Micron-scale collapsed
facets at the fingertip bowl poles are cleaned during STL tessellation;
no holes are filled and no mechanism geometry is repaired or altered.

Outputs in `output/wallet_merge/` include the print STL, individual component
STLs, `merge_report.json`, and `cascade_wallet_clip_closed_preview.stl`.
The closed file is **for inspection only**, not printing: its nominally
contacting plate and cap faces overlap at zero clearance. The report checks
that magnet chambers/cap seats are open, that the card mechanism remains
clear, and that both clip pieces clear the shell at sampled angles, including
a roughly 3 mm cash configuration. Full physical card-lever actuation,
print tolerances, magnetic holding force and fatigue still need a print test.

The card-space trim uses a true plane at Y=9.4 mm, without an oversized
cutting box. The merger remains a measured fit for the supplied wallet STL.

The primary hinge barrel end rims have **0.3 mm roundovers**, and the small
second hinge has **0.2 mm roundovers**. The bore diameters, printed pins and
axial face positions stay unchanged. Barrel diameters follow the plate
thickness; the second hinge retains 0.8 mm bearing walls along its main span,
with a short rounded lead-in at the end rims.
Printing pads now meet the barrel curves at one-third of their radius height,
removing the previous projecting lips while retaining a flat bed-contact
land. Their widths follow the barrel radii rather than protruding beyond them.

![Hinge ends before and after rounding](docs/hinge_end_rounding.png)

## Mixed-filament clip with TPU 95A bottom

[mixed_filament_money_clip.py](mixed_filament_money_clip.py) is a separate
variant of the magnetic clip. It replaces both pin hinges and the short root
link with one continuous **TPU 95A bottom section**. Both magnet plates remain
rigid PLA, **3.4 mm thick**, with the same sixteen 10 × 5 × 2 mm magnets,
0.8 mm backing and individual flush 0.4 mm snap covers.

![Upright rigid plates with TPU 95A bottom](docs/mixed_filament_money_clip.png)

The two jaws **print upright, facing each other in the closed orientation**.
A **0.6 mm gap** keeps their facing surfaces apart during printing; printing
them touching would fuse the rigid faces. The exposed TPU section is now
**6 mm high**, half the previous 12 mm. Thin **0.8 mm TPU webs** widen
around Z=4 mm and flare into full-thickness roots at Z=6 mm. The four
web-to-root corners now have **0.8 mm tangent rounds** (`WEB_ROOT_RADIUS`).
These add material at the concave corners to soften the transition into
the anchors. The straight webs retain their 0.8 mm thickness, the TPU/PLA
seam stays at Z=6 mm, and all buried keys and rigid face skins keep their
dimensions. The rounds also fit the 4 mm side-loading plates used by the
native wallet and remain clear of the recessed wallet wall.

![Rounded TPU web-to-anchor roots, with an enlarged profile comparison](docs/tpu_web_root_rounding.png)

The curved inner
bend and flat sole replace the projecting barrels. Curved lower bevels and
gradual root tapers limit outward growth to 45 degrees or less. The lower
section is all TPU; the magnet-bearing portion stays rigid so its snap seats
hold their shape. Loose covers still print flange-down beside the clip.

Four perforated dovetail keys attach each rigid plate to the TPU. Their
buried overlap is **6 mm**, increased from 3.6 mm to provide more contact
area while keeping the visible TPU short. Heads are 6 mm wide, necks
3.2 mm wide and cores 1.8 mm thick. Rigid skins 0.8 mm thick enclose both
faces of every key. A **2.4 × 2.4 mm diamond window** passes through each
head; PLA fills these windows and joins the enclosing face skins through
the TPU. These eight rigid bridges and the wider heads resist peeling and
sliding without relying solely on material adhesion. The TPU surrounding
each opening retains at least 0.8 mm at the top and 1.8 mm along the sides.
Windows and head flares use 45-degree slopes, with the two materials
supporting each other during the same print. Anchors end at Z=12 mm,
below the first magnet seats. This improves contact area and mechanical
retention; it does not establish the chemical bond strength of PLA and TPU.

![Cutaway of PLA bridges through the buried TPU keys](docs/mixed_filament_joint_detail.png)
This inspection cutaway removes one outer PLA skin to expose the buried
TPU anchors and the rigid bridges through their diamond windows.

The ready-to-slice assembly is
[models/mixed_filament_money_clip_print.3mf](models/mixed_filament_money_clip_print.3mf).
Import it as **one assembly with separate parts**. Assign the named
**TPU 95A - flexible bottom and captured anchors** part to TPU 95A; assign
both plates and all sixteen caps to PLA. Colors and material names do not
automatically select printer extruders. Keep the two plates and flexible
bottom in their saved relative positions. Separate aligned material STLs
are also provided in `models/` for slicers that need them.

```sh
uv run mixed_filament_money_clip.py
uv run --extra viewer mixed_filament_money_clip.py --view
uv run --extra viewer mixed_filament_money_clip.py --view --view-state closed
# CAD and mesh validation dependencies are installed by uv sync.
uv run python -m unittest discover -s tests -p test_mixed_filament_money_clip.py -v
```

Exports go to `output/mixed_filament/`: one assembly 3MF, printing and
assembled inspection STEPs, separate rigid/TPU/cap STLs, and a parameter
report. The `closed` view installs the caps and retains the 0.6 mm print gap;
it does not simulate TPU deformation. The model is a starting point for
TPU 95A: flexibility, repeated bending, material interfaces and magnet
retention still need a physical trial. This variant does not alter the
original pin-hinge design or the existing wallet merge.

## Cascade wallet with the mixed-filament clip

The recessed wallet version of the TPU clip is
[models/cascade_wallet_mixed_print.3mf](models/cascade_wallet_mixed_print.3mf).
It attaches to the **lever-free +Y back** of the same supplied Cascade V3
wallet. The fixed magnet plate is fused into the PLA shell. Both clip plates
and the wallet print upright, with the **0.6 mm release gap** between the
money-facing surfaces. Sixteen loose PLA magnet covers print beside them.

![Merged wallet with upright TPU money clip](docs/cascade_wallet_mixed_closed.png)

The fixed money-facing surface is **0.9 mm beyond the original wallet back**.
Its side and top edges blend into the existing wall. The inspection assembly,
including the 0.6 mm print gap, is approximately **60 × 20.8 × 106.5 mm**.
The original card-facing boundary at Y=9.4 mm and card-lifting mechanism
are preserved. A **0.8 mm rigid backing wall** remains behind the TPU bend.
Clearance is cut into the outer wall below the fixed plate so it can flex;
only the rear of the fixed TPU root taper is trimmed to fit, with a sloping
transition into the original anchor plane. All eight buried dovetail anchors
and their PLA bridges remain intact. The exposed TPU section stays 6 mm high.

Import the 3MF as **one assembly** into the Creator 5 slicer profile. Assign
**TPU 95A - Flexible bottom and captured anchors** to its TPU tool. Assign
the wallet, card mechanism, moving plate and all caps to PLA. Material names
and colors are provided, but tool assignment must be checked in the slicer.
Keep every part in its relative position; the card mechanism is a separate
print-in-place part. Separate, aligned material files are also available:

- [models/cascade_wallet_mixed_pla.stl](models/cascade_wallet_mixed_pla.stl)
  contains the 19 rigid parts.
- [models/cascade_wallet_mixed_tpu.stl](models/cascade_wallet_mixed_tpu.stl)
  contains the single continuous flexure.

Regenerate or inspect the actual exported meshes with
[merge_wallet_mixed_clip.py](merge_wallet_mixed_clip.py):

```sh
uv sync
uv run merge_wallet_mixed_clip.py
uv run --extra viewer merge_wallet_mixed_clip.py --view
uv run --extra viewer merge_wallet_mixed_clip.py --view --view-state closed
uv run python -m unittest discover -s tests -p 'test_*mixed*.py' -v
```

Outputs in `output/wallet_mixed_merge/` include the 3MF, material STLs,
individual component STLs, assembled inspection meshes and `merge_report.json`.
The `closed` view installs the covers and retains the printing gap; it does
not simulate bending the TPU. Viewing uses the browser server or VS Code
extension. Checks cover watertight exported parts, the unchanged card
mechanism, card-space/backing preservation, free magnet seats, anchor bridges,
bend clearance and sampled outward movement of the rigid plate. Those
samples do not establish the real TPU motion, fatigue life or printing
reliability; the assembled wallet still needs a physical trial.

## Native parametric wallet, 3–9 cards

[parametric_wallet.py](parametric_wallet.py) builds a new wallet entirely in
**build123d**, including the case, captive lifter, pivot and thumb button.
It does not import the Cascade STL. Set `WalletParameters(card_count=3)`
through `card_count=9`, or use `--cards` on the command line.

The card-contact fingers are inside the case. A **12 × 6.4 mm oval thumb
button** travels along a narrow **arc slot**. Its **2.4 mm-thick pad** rolls
smoothly toward the wallet around its outside. It projects **2.7 mm** from
the front, including the unchanged 0.3 mm running clearance.

The shallow **0.4 mm thumb valley** rises directly into two rounded
shoulders in a slice through the button. The shoulders immediately curve
back toward the wallet, with no flat band around the dip. The crests span
about **9.2 × 4.9 mm**, and the center retains **2 mm of material**. The
front valley and shoulders form one continuous curve; the rear roll joins
it with matching tangent and curvature and ends at a flat seat for the stem.
The lifter uses finer mesh sampling to preserve this shallow curve in
the exported print files.

`button_width`, `button_height`, `button_thickness`, `button_edge_radius`
and `button_dish_depth` control the pad. Set the dish depth to zero for a
flat capsule face. `button_edge_radius` controls nominal shoulder rounding;
the dished profile uses blended curves rather than fixed-radius arcs.
Rounding is limited automatically for thinner pads. `edge_radius=0`
disables the case fillets and the extra rim fillets of a flat button.

![Earlier inset dip and the continuous oval valley with rolled shoulders](docs/wallet_thumb_button.png)

![Button slice showing a high valley between two rounded crests](docs/wallet_thumb_button_section.png)

![Native wallet arc slot and thumb button](docs/parametric_wallet_front.png)

The rocker has one step per card across the stack. The **button-side card
rises least**, and each card behind it rises farther, exposing the card
faces from the button side. The default overall lift spread is **17.85 mm**.
It stays constant as capacity changes, so fewer cards have a larger stagger:

| Cards | Case depth, excluding button/clip | Stagger between adjacent raised cards |
| --- | --- | --- |
| 3 | 7.0 mm | 8.9 mm |
| 6 | 9.4 mm | 3.6 mm |
| 9 | 11.8 mm | 2.2 mm |

Each lifting surface is a **quadratic Bezier curve all the way to the
base**, with control points `(toe_x, 0)`, `(toe_x, card_rest_z)` and
`(crest_x, card_rest_z)`. It has a vertical tangent at the toe and a
horizontal tangent at the crest. `lifter_crest_x=None` places the front
crest directly above the pivot, giving zero initial card-rise slope for
that card. Other crests spread 1 mm toward the left over the whole stack
(`lifter_crest_spread`), retaining a gentle initial rise. Moving the crests
left increases the initial rise rate. `lifter_crest_x` replaces the
previous `lifter_end_radius` and `lifter_flat_fraction` settings.

The slow initial rise provides more mechanical advantage while the cards
pass through the retaining lips. The rear card rises **1.23 mm in the
first 5 degrees**, compared with **3.45 mm** with the previous 8 mm round
toe. This is a quadratic *surface*, not an imposed angle-squared lift law
over the whole stroke. The CAD surface follows that quadratic to within
**0.001 mm**, using fine chords to avoid CAD-kernel meshing failures at the
step boundaries. The base stays flat for printing, and the pivot bore
retains at least 0.8 mm of surrounding material with the default dimensions.

The longest end remains at `longest_toe_x=-26.5`, leaving **0.99 mm to the
inner side wall** at rest. The shortest end is at `shortest_toe_x=-4.1`.
Intermediate toes are spaced by their calculated full-open lift, so the
raised fan stays even despite the nonlinear cam profile. These endpoints,
the crest, `card_rest_z` and `travel_degrees` control the rise and spread.

![Quadratic cam profiles and progressive lift compared with the previous round toes](docs/quadratic_lifter_motion.png)

![Extended internal lifter and rounded thumb pad](docs/parametric_wallet_lifter.png)

Defaults fit nominal **53.98 × 85.6 mm ID-1 cards**, with **0.8 mm pitch**
per card. The case is about **59 × 97.2 mm** in width and height. Adjust
`card_thickness` or `--card-thickness` to suit your actual cards. Inspection
cards have the nominal **3.18 mm corner radius** (`card_corner_radius`).

The case has **3 mm outline corners** (`corner_radius`) and **0.6 mm 3D
rounds** on the front/back face perimeters (`edge_radius`). Smaller
**0.15 mm rounds** soften the accessible mouth rims and
tracker finger notch. Functional axle and internal floor clearances keep
their dimensions. The thumb button also has rounded face edges. Set
`edge_radius=0` to disable the 3D edge rounds.

The **whole top corners flex outward** to release the cards. Two offset
relief cuts in each **front and back broad face** leave **45-degree spring
roots** below the corners. The upper cut curves down from the rim and
turns inward; the lower cut approaches from the outer edge, as in the sketch.
The reinforced defaults use a **24 mm flexing region**, **8 mm diagonal run**
and **2.4 mm spring width**, increased from 1.6 mm. A **4 mm-radius tangent
bend** joins the vertical stem to the diagonal base instead of the previous
tighter Bezier turn. Each slot keeps **0.3 mm normal clearance** and rounded
closed ends, with 1.2 mm of case below those ends.

The outer side wall is relieved at the lower root, leaving a **continuous
1.2 mm inner card guide**, increased from 0.8 mm. The thicker diagonal arms
and guides are intended to give firmer retention with PETG while reducing
stress at the bend where a dropped wallet cracked. The flexing length and
lip projection keep their existing values.
Cards encounter a smooth, unbroken side surface through the retaining lip.
The main case perimeter and card-mouth rims remain rounded.

The rounded noses project **1.4 mm from the cavity wall**, overlapping the
centered card outline by **0.9 mm per side**, up from 0.5 mm. Lower ramps
open the corners as cards lift; upper curves guide cards back in. The
**1 mm-radius retaining rolls** reach the same top plane as the case
(**97.2 mm** by default). Their crowns
sit flush with the rim. A continuous curved shoulder extends from each
outer wall into the crown, then turns inward around the rounded retaining
nose. The lower return blends into a tangent ramp with at most 45 degrees
of inward overhang; the nose projects **1.4 mm** into the cavity.
Stored rounded cards fit without holding the corners spread. Required
outward travel is **1.0 mm per side** to clear a card with 0.1 mm allowance.
The extra overlap is intended to resist accidental card release when the
wallet is set down sharply; insertion and lifting can take more force.
The diagonal roots still cross layer bonds in the upright print. Strength,
fatigue, creep and operating force need a physical trial with the intended
filament and print settings; CAD clearance checks do not establish a strength gain.

![Previous and deeper retaining lips, with the fully lowered card outline](docs/wallet_lip_overlap.png)

![Paired face cuts form 45-degree roots below the top corners](docs/parametric_wallet_catches.png)

Gold highlights the spring geometry; the case prints as one piece.

![Mid-depth section showing uninterrupted card side guides](docs/parametric_wallet_retainer_section.png)

![Close-up of the continuous shoulder and rounded inward return](docs/parametric_wallet_retainer_profile.png)

`catch_length`, `catch_face_gap`, `catch_projection`, `catch_root_run`,
`catch_root_width`, `catch_root_radius` and `catch_guide_thickness` adjust this design. `side_wall`
sets the full corner-wall envelope above and below the relieved root.
Validation reserves room for the diagonal roots, guide and rounded lips.
`top_catches=False` removes the noses and root reliefs. With the tracker
option, the divider rails stop below the flexures. Both compartments share
the corner clamps; the tracker stays on its independent fixed floor.

Use the complete wallet for the PETG print trial. Use the filament maker's
PETG profile, at least four wall loops, and check that the roots slice solid.
The part labels and `wallet_pla.stl` filename identify the rigid group; those
parts can be assigned PETG in the slicer. Keep the named TPU 95A component
assigned to TPU for the mixed-filament clip. Evaluate insertion force,
ejection and drop retention with the intended cards; CAD checks establish
clearance and connectivity, not a measured grip or impact strength.

![Wallet interior with the back wall hidden](docs/parametric_wallet_inside.png)

The stack can move in depth, so actual card thickness and position can
change which lifting step a card contacts. Match `--card-thickness` to your
cards and check the stagger with a print. The inspection cards are
positioned against the **button-side front wall**; this is the intended
stack position for the reversed fan. Shifting the stack rearward can make
adjacent cards contact the same higher step.

The thumb button rotates the internal cam through 55 degrees. At full
travel, cards rise about **13.3–31.2 mm**, from front to back. The thumb
button and its **3.2 mm stem** sit at `button_x=0.0`, `button_z=3.2`, keeping
0.8 mm of material around the stem in the parabolic front finger and room
to round the slot rim. The button lever radius is **21.0 mm**, and its full
arc travel is about **20.2 mm**. Wallet height and rotation are unchanged.
Actual operating force, friction and lip release still need a physical trial.
Slide the button back down the arc before inserting cards. The mechanism
is manually returned; there is no automatic return spring. The pivot end
swings through the floor opening, reaching about 1.5 mm below the case during
travel.

![Button-side view of six cards at staggered heights](docs/parametric_wallet_raised.png)

### Optional fixed Pebblebee card slot

Set **`tracker_slot=True`** in `WalletParameters`, or pass **`--tracker-slot`**,
to add a separate pocket behind the lifting cards. The **3–9 card count
applies to the lifting cards**; the tracker is an additional card. The
option is off by default.

The tracker rests on a fixed ledge with its top aligned to the fully
lowered bank cards. The nominal card height is **85.6 mm**; both top edges
are at **95.6 mm** with the defaults. Set `tracker_height` or
`--tracker-height` to a measured tracker height if it differs. Its ledge
automatically moves up or down to keep the tops level.

A **0.8 mm divider** (`tracker_divider`) shields the full card-lifter sweep.
Its height follows the mechanism plus **0.8 mm clearance**
(`tracker_divider_clearance`), rounded up to a 0.2 mm increment. With the
defaults, the lifter reaches **43.04 mm** and the solid divider ends at
**44 mm**. The centre above it is open.

Two **2 mm-wide side rails** (`tracker_rail_width`) continue to **72.6 mm**,
just below the top latch cutouts at 73.2 mm. Their height follows the
latch position, leaving room for its rounded slot ends and flexing corners.
The rail roots and exposed edges are rounded for card insertion. The
tops have broad **2 mm-radius curved lead-ins** that blend into the
side walls, replacing the flat ends. These rounds follow the rail width
and available height. The retaining noses stay continuous across both
card compartments.

![Low lifter shield and side rails with the broad walls hidden](docs/parametric_wallet_divider.png)

The shared top corner clamps retain the tracker. A **6 mm radius half-moon
notch** aligns the front and rear walls above the open divider for manual
removal and charging. Its upper shoulders have **2 mm tangent rounds**
into the horizontal top edge, keeping the scoop 6 mm deep and smoothing
both walls. Adjust `tracker_notch_shoulder_radius` to change these rounds;
zero restores the sharp shoulder outline. The tracker stays at its seated
height when the button raises the other cards.

![Top notch shoulders before and after adding tangent rounds](docs/wallet_notch_shoulder_rounding.png)

![Aligned half-moon access above the open divider](docs/parametric_wallet_notch.png)

![Fixed tracker pocket with the lifting cards raised](docs/parametric_wallet_tracker.png)

![Fully lowered cards and tracker with level top edges](docs/parametric_wallet_stowed.png)

The default **`tracker_thickness` is 1.78 mm** for the Pebblebee Card 5.
Set `tracker_thickness` or
`--tracker-thickness` for another tracker or your measured fit. The slot
uses the regular card width and corner radius and the configured tracker
height, with `axial_clearance` on each face (0.3 mm by default). The default pocket depth
is **2.38 mm**. Added wallet depth is:

`tracker_divider + tracker_thickness + 2 * axial_clearance`

With the default dimensions this adds **3.18 mm**, taking the six-card case
from 9.4 to **12.58 mm** deep, excluding the button and money clip. Width,
height and the lifting-card chamber dimensions stay the same. The tracker
is an inspection-only object in `wallet_stowed.step` and `wallet_raised.step`;
printing exports contain the empty pocket. As with the lifting cards,
`top_catches=False` disables its catches too.

```sh
uv run parametric_wallet.py --cards 6 --tracker-slot --tracker-thickness 1.78
uv run parametric_wallet.py --cards 6 --clip hinged --tracker-slot
uv run --extra viewer parametric_wallet.py --cards 6 --clip mixed --tracker-slot --view --view-state raised
uv run --extra viewer parametric_wallet.py --cards 6 --tracker-slot --view --view-state stowed
uv run python -m unittest discover -s tests -p test_tracker_wallet.py -v
```

Six-card examples for the **1.78 mm Pebblebee Card 5**:

- [Fixed tracker slot, without a clip](models/parametric_wallet_6_cards_none_tracker.3mf)
- [Fixed tracker slot and hinged clip](models/parametric_wallet_6_cards_hinged_tracker.3mf)
- [Fixed tracker slot and mixed-filament clip](models/parametric_wallet_6_cards_mixed_tracker.3mf)

### Money clip and export options

The rear mount follows the card chamber depth, and supports both existing
money clips without fixed Cascade dimensions:

- `--clip none`: wallet and card lifter.
- `--clip hinged`: existing captive-pin money clip, with the fixed plate
  recessed into the back. With side-loading trays, the wallet and closing
  plate both print upright. The second joint is set to **−90 degrees**;
  only the short link between the two captive joints stays flat.
  The legacy `--magnet-loading caps` option keeps its original flat closing plate.
- `--clip mixed`: existing PLA/TPU 95A clip, with both jaws upright and a
  0.6 mm release gap. Buried TPU anchors and PLA bridges are preserved.

By default, both clip options use **eight independent side-loading trays**, each holding
two 10 × 5 × 2 mm magnets. Each plate has four trays: one for each row and
side. There are still **16 magnets total**, in the same positions.
The **0.8 mm money-facing skin** is part of the plate, giving two nominal
0.4 mm extrusion widths when the jaws print upright. The previous 0.4 mm
skin could disappear when the slicer's wall width exceeded its thickness.
There are no separate face caps. Their fixed plate edges blend into the case,
with 0.8 mm backing behind the magnet chambers. Mounting locations derive
from `rear_wall_inner_y`, which
equals `back_inner_y` when the tracker slot is off. With the tracker slot
enabled, this plane moves behind the tracker pocket. Changing card count
or tracker thickness moves the entire clip to the new back wall.

![Section comparing the previous 0.4 mm face with the updated 0.8 mm face](docs/magnet_face_skin.png)

#### Large magnets with integral latches

`--magnet-loading edge` selects the thin **20 × 10 × 1 mm magnet trial**
for either clip. Each face holds two parallel bars, **four magnets total**,
with a solid **12.8 mm center rib**, widened from 3 mm by moving the magnets
toward the sides. The existing small-magnet design remains the default.

```sh
uv run parametric_wallet.py --cards 6 --clip mixed --magnet-loading edge
uv run parametric_wallet.py --cards 6 --clip hinged --tracker-slot \
  --magnet-loading edge --back-wall 2.2
uv run --extra viewer parametric_wallet.py --cards 6 --clip mixed \
  --magnet-loading edge --view --view-state stowed
```

The plates are **2.2 mm thick**: **0.6 mm backing + 1 mm magnet + 0.6 mm
money-facing PLA**. Each plate is 1.2 mm thinner than the preceding 3.4 mm
design. The fixed plate fits **flush inside the default 2.4 mm wallet wall**,
which adds 0.2 mm of backing behind it. No thicker wallet wall is needed.
Use `--back-wall 2.2` for the minimum wall with 0.6 mm skins on both sides.
The smooth pockets are exactly 1 mm deep with no extra depth clearance or
friction ribs.
An integral edge catch on one diagonal spring stops each magnet from
sliding back out, and the continuous PLA face takes the magnetic pull.
There are **no separate trays or covers**.

Each seated magnet ends **2.0 mm inside the clip's side edge**, reduced from
6.9 mm. The loading channel is **12.1 mm long** instead of 17 mm, with only
0.1 mm between the inner magnet edge and its stop. This shortens the insertion
distance and removes the long empty entry corridor. The 2 mm recess leaves
room for the release catch and the finger bowls' existing 1.8 mm reach
without thinning the PLA over the magnet. Through-plate thickness is 2.2 mm:
1 mm for the magnet plus the two 0.6 mm walls.

The fixed separator above the release opening has a **0.4 mm minimum wall**,
including a **0.4 × 0.4 mm solid lip** at each side entrance. The spring and
release pad sit slightly lower to preserve their motion and blade access.
The latch is 0.6 mm deep, with 0.2 mm clearances to both face skins. The
center rib remains 12.8 mm wide.

![Section showing the 0.4 mm solid separator beside the release pad](docs/edge_grip_release_wall.png)

Both plates print upright. The magnet pockets have **flat roofs**, bridging
only **1 mm** between the PLA skins; the small tool grooves bridge **0.8 mm**.
The former peaked roofs have been removed. Catch undersides and diagonal springs
retain their 45-degree slopes, and the outside wallet entries remain rounded.
Keep slicer supports out of those channels and spring clearances. The projecting card
button can still use slicer support. On mixed-filament wallets, assign only
the part labelled **TPU 95A** to TPU; the magnet catches remain PLA. Its
captured anchor cores are reduced to 1 mm, leaving 0.6 mm PLA skins and
retaining the rigid bridges through the keys. The flexible web remains 0.8 mm.

The hinged version keeps a **3 mm lower bearing collar** around its existing
1.2 mm axle and 0.3 mm radial clearance. This preserves a 0.6 mm bearing wall
while the magnet plates stay 2.2 mm thick. A matching relief in the wallet
lets that collar close; its roof slopes at 45 degrees for upright printing.

Enable **variable-width walls** so the slicer produces the 0.6 mm faces and
latch, and check the preview before printing. Keep the 0.2 mm spring gaps
clear of supports. This is a thin-wall trial: start with the fit sample to
check the skin, latch and magnet fit on your printer. Printing two samples
also lets you try the magnetic grip across bills before printing a wallet.

Start with the small [upright fit test](models/edge_grip_magnet_fit_test.3mf)
and your actual magnets:

```sh
uv run edge_grip_magnets.py
uv run --extra viewer edge_grip_magnets.py --view --view-state loaded
```

Insert each magnet from its nearest side, past the catch and against the
center stop. The pocket follows the 1 mm thickness with no extra
depth slack, but printer tolerances and magnet coatings still affect the fit.
Try the sample first: a 1 mm CAD opening can print tight. The small
in-plane loading clearances remain, and rattle-free retention and release
force need a physical trial. The former `--interference` and
`--magnet-interference` options have been removed with the ribs.

To remove a magnet, insert a fine blade or metal tip (approximately **0.6 mm
wide × 0.4 mm thick**) through the small groove below the side entry. The flat pad
is at the clip edge; the blade reaches only about **0.6 mm inside the clip**,
after passing through the wallet's open side guide. Press the pad toward
the wallet bottom, about **0.6 mm**, following its outward motion with the
blade as the diagonal spring bends. Draw the magnet outward while holding
the catch down. A spare magnet against the outside of the PLA face can
help pull it toward the entry. The pad is flush when latched.

Generated output directories end in `_edge_20x10`, separate from the
small-magnet exports. `wallet_print.3mf` contains four printed parts and
there is no magnet-tray export. The `stowed` and `raised` viewer states
include magnet proxies for inspection; those proxies are excluded from
the print files.

Six-card examples:

- [Hinged clip](models/parametric_wallet_6_cards_hinged_edge_20x10.3mf)
- [PLA/TPU clip](models/parametric_wallet_6_cards_mixed_edge_20x10.3mf)
- [Hinged clip with tracker and flush fixed plate](models/parametric_wallet_6_cards_hinged_tracker_flush_edge_20x10.3mf)
- [PLA/TPU clip with tracker and flush fixed plate](models/parametric_wallet_6_cards_mixed_tracker_flush_edge_20x10.3mf)

![Cutaway of the wider center rib, shallow loading pockets and edge spring catches](docs/edge_grip_magnets.png)

Use **`back_wall=4.4`**, or **`--back-wall 4.4`**, to make the fixed side-loading
plate **flush with the surrounding wallet back**. The minimum wall is
2.2 mm. At 4.4 mm the magnet backing is 0.8 mm; thicker walls add material
behind the plate and move the clip outward to keep its face flush. Hinge
and TPU clearances follow that mounting plane. The card chamber keeps its
capacity. The moving jaw and hinge still sit outside the wall. An existing
4 mm back-wall setting remains valid and leaves the fixed plate raised by 0.4 mm.

```sh
uv run parametric_wallet.py --cards 6 --clip hinged --tracker-slot --back-wall 4.4 \
  --output output/parametric_wallet/6_cards_hinged_tracker_flush
```

Six-card examples with a **4.4 mm back wall**:

- Hinged clip: [without tracker](models/parametric_wallet_6_cards_hinged_flush.3mf),
  [with tracker](models/parametric_wallet_6_cards_hinged_tracker_flush.3mf).
- PLA/TPU clip: [without tracker](models/parametric_wallet_6_cards_mixed_flush.3mf),
  [with tracker](models/parametric_wallet_6_cards_mixed_tracker_flush.3mf).

![Fixed plate at the middle rib: raised with a 2.4 mm wall, flush with a 4.4 mm wall](docs/wallet_flush_back_wall.png)

![Hinged tracker wallet with its fixed plate flush in a 4.4 mm back wall](docs/hinged_wallet_flush.png)

Both plates load from **both side edges**. Each row has two blind pockets,
leaving a continuous **2.8 mm-wide centre spine** through the full plate
thickness. The interior horizontal ribs between rows stay intact. The inner
magnets move 0.6 mm outward to keep the insert walls printable; matching magnet
positions are used on both plates.

The recessed inserts **stop at the edges of the 37 mm-wide money-clip
plate**, leaving two open loading grooves on each side of the wallet.
The grooves have symmetric curved shoulders above and below each magnet
row, with smooth transitions into the 0.8 mm backing and the wallet face.
The upper curves stay within a 45-degree overhang limit in the upright
print pose.

The four groove exits have rounds at the wallet's outside edges: up to
**0.6 mm** for the usual guides and **0.25 mm** for the tighter deep guides.
These soften the wallet corners without changing the recessed money-clip
plate, tray seats or latches. They follow `edge_radius` up to these limits;
`edge_radius=0` disables these rounds too.
Deep guides use short curved transitions to preserve at least **0.8 mm
between the rows**. The ramps stay at 45 degrees for shallower walls and
reach about **48 degrees** at the full 4.4 mm flush depth, keeping the
existing magnet positions and tray fit.

![Wallet loading exit before and after rounding only the outside corner](docs/wallet_loading_corner_rounding.png)

**Peaked end caps** close the main plate entrances and seat in shallow rebates;
their fixed edges retain 0.1 mm fit seams. Blind finger holds keep a solid
wall behind the grip recesses.
Each two-magnet tray has its own **0.8 mm-thick latch arm**.
Both recessed and closing inserts latch **inside the money-clip plate**.
The free end of the long outer arm now continues into a **flush movable
corner of the end cap**. A blade entering through the side loading groove
pushes this corner directly toward the magnets, moving the locking tooth
out of its pocket. The movable corner is the end of the same straight
**0.8 mm-wide rail**, with a **0.90 mm travel gap** and a rounded free end.
The fixed cap has one straight clearance edge. The slot stops at the first
magnet opening, leaving the middle divider solid. No tabs or handles
project beyond the installed plate or tray end cap.

To remove a tray:

1. Open the clip. Slide a small flathead screwdriver or thin metal blade
   through the side loading groove, beside the movable corner of the tray
   cap. A **1.5 mm-wide, 0.4 mm-thick** precision blade fits the modeled
   path; its width lies across the plate thickness.
2. Push the corner **toward the magnet windows**, in the plane of the tray,
   by about **0.80 mm**. Keep the blade against the moving corner while
   using the existing blind end-cap groove to start the tray outward by
   **0.5–1 mm**. A fingernail or a second thin blade can grip that groove.
3. Remove the release tool and continue sliding the tray out through the
   side groove. The channel wall keeps the tooth inward after it clears
   the latch pocket. Slide it back in until it snaps into place.

The rectangular depression on the front cap is the blind pull groove
used in step 2. It is **3 mm wide, 0.6 mm high and 0.3 mm deep**, giving a
fingernail or a second thin blade purchase while the side latch is held inward.

The replacement trays fit the existing side-loading clip bodies: channel,
entrance seat and pocket dimensions remain the same. The previous face
inspection wells remain in the bodies, but are not needed to operate the
new corner release. Magnet positions and the entrance-cap dimensions remain
the same. The larger tooth tapers from **0.6 to 0.4 mm reach**. Its arm and
the adjoining frame share one straight outside edge, without a curved
shoulder, tapered joining pad or stepped neck. The root ends square at
the magnet opening.
Inserts print flat beside the wallet in PLA, including in the
mixed-filament version. The spring beam retains its full **0.8 × 2.6 mm**
section, and the locking tooth is square for its full **2.6 mm** height.
The backing remains sealed. Clearance checks use an assumed cantilever
bend; release force and printed tolerances still need a fit-test print.

For an existing wallet, print just the replacement [left tray](models/magnet_tray_left.stl)
and [right tray](models/magnet_tray_right.stl); each jaw uses two of each.
The fit-test command also exports these individual STL files.

![Direct blade contact on the flush end-cap corner connected to the latch arm](docs/magnet_tray_release.png)

The trays print separately and flat on the bed, without connecting bridges.
The connector seats have been removed from both plates, restoring solid
material between the rows all the way to the plate edges. Each tray can be
loaded, latched and replaced independently.

The row frames span **12.54 mm**, excluding the tooth and entrance cap.
Maximum nominal tooth engagement is
**0.40 mm**. The tooth has **0.05 mm nominal tip clearance** inside the
existing pocket. Closing the former divider gap shortens the free arm, so
the modeled end travel is **0.80 mm**,
leaving over **0.07 mm** to a
nominal loaded magnet under the assumed bend. Check release and repeated
insertion with the fit sample and your actual printer and magnets before
printing a complete wallet.

The carrier frame is **2.6 mm thick**. Each magnet seats on **0.2 mm corner
stops**, beneath two opposed retaining tabs with curved entries and
**45-degree undersides**. Each tab contacts **3.2 mm** of magnet edge,
twice the former 1.6 mm. The pocket is **10.1 × 5.1 mm**, and the 2 mm
magnet has **0.1 mm total vertical clearance** between the stops and tabs,
down from 0.2 mm. The upper tabs build inward gradually
without a flat unsupported ledge; the bottom stops remain flat on the bed.
The back edge and middle crossbars are now solid. The narrow cuts behind
the magnet tabs and their free ends have been removed; the long outer
latch slot and the flush release corner remain.
The retaining ledges remain present when sliced at 0.2 mm layer height.
Seat one magnet edge under a tab, then press the opposite edge down from
the upper face before sliding the tray into place. The solid crossbars
make the tabs stiffer: test one loose tray with the actual magnets first.

![Magnet seating on the corner stops beneath longer retaining tabs](docs/side_loading_snap_carrier.png)

[Section through the sloped upper catch](docs/side_loading_catch_profile.png)

The carriers need **2.8 mm-deep channels**, making the side-loading plates
**4.4 mm thick** instead of 3.4 mm. The end caps on both plates are 2.8 mm deep,
which is also the maximum print height of each flat tray.
The tabs add about 0.3 mm of plastic in
front of each magnet, giving a minimum 1.1 mm magnet-to-money-face distance
including the plate skin. This extra spacing can reduce magnetic pull; test
the snap retention and holding strength with the fit sample and actual magnets.

The default 10 × 5 mm tray channels and port seats have **45-degree roofs**
on both plates. The 20 × 10 mm `edge` variant uses the flat bridges described
above. The hinged closing plate now stands upright beyond the second
joint, removing its former **12.8 mm channel and 14.2 mm port-seat bridges**.
Three closing bearings support its centre and outside corners. The two
intervening shoulders slope upward below the first loading row, and small
flat feet grow into the bearings at 45 degrees. The original 1.2 mm captive
axle, 0.3 mm radial gap and 0.35 mm axial gaps remain.
The short link stays flat, and the plate can rotate from upright to flat;
opposite rotations at the two joints keep the clamping faces parallel as
the clip closes. Preserve the 3MF assembly positions and keep slicer supports
out of the channels and joints. The release wells close with 45-degree
shoulders and only a **1 mm final roof bridge**. Latch fit, magnet retention
and hinge freedom need a physical print trial.
The pin-joint envelopes follow the thicker plates while keeping their
original clearances; the TPU flexure web remains 0.8 mm thick.

![Hinged wallet with an upright closing plate and flat root link](docs/hinged_wallet_upright.png)

![Section through an upright closing-plate channel roof](docs/hinged_clip_upright_channel.png)

Start with the [side-loading fit test](models/side_loading_fit_test.3mf):
one upright two-row wall sample and four trays, using eight magnets.
It includes the centre spine, open scallops, independent latches and port
covers. To regenerate it for a different wallet width or back-wall thickness:

```sh
uv run side_loading_magnets.py --wallet-width 58.98 --back-wall 2.4
```

![Two-row wall sample and its opposed inserts](docs/side_loading_fit_test.png)

Match each magnet's polarity to its opposing mate, then press both
magnets past the small catches until they sit on the corner stops. They
stay captured while handling the tray. Slide the preloaded carrier through
the outside-edge groove until its latch seats; the same loading process
applies to the closing plate. No temporary paper backing is needed.

`--magnet-loading caps` retains the previous sixteen individual snap caps
and writes to a separate `_caps` output directory. The standalone money-clip
and imported Cascade-wallet scripts retain their original cap design.

![Native wallet with mixed-filament clip](docs/parametric_wallet_mixed.png)

![Short seated inserts leave the curved wallet grooves open](docs/side_loading_closed.png)

![One independent two-magnet tray with its internal latch](docs/side_loading_peaked_entry.png)

![Cutaway showing the centre spine and opposed inserts](docs/side_loading_wallet.png)

```sh
uv sync
uv run parametric_wallet.py --cards 6
uv run parametric_wallet.py --cards 3 --clip hinged
uv run parametric_wallet.py --cards 9 --clip mixed
uv run parametric_wallet.py --cards 6 --card-thickness 0.76 --clip mixed
uv run --extra viewer parametric_wallet.py --cards 6 --view
uv run --extra viewer parametric_wallet.py --cards 6 --view --view-state raised
uv run --extra viewer parametric_wallet.py --cards 6 --clip mixed --view --view-state trays
# Exported-mesh test dependencies are included in the project.
uv run python -m unittest discover -s tests -p test_parametric_wallet.py -v
```

Six-card examples ready to import as one assembly:

- [Wallet without a clip](models/parametric_wallet_6_cards_none.3mf)
- [Wallet with the hinged clip](models/parametric_wallet_6_cards_hinged.3mf)
- [Wallet with the mixed-filament clip](models/parametric_wallet_6_cards_mixed.3mf)

Print the [eight loose magnet trays](models/magnet_trays.3mf) separately for
either clip style, with or without the tracker slot. Each wallet needs
four left trays and four right trays; they are all PLA.

Use `--view --view-state trays` with `--clip mixed` or `--clip hinged` to
show only the eight loose trays from the exported `magnet_trays.step`.
In PyCharm, add these view options to your existing script arguments.
The `stowed` and `raised` views show the trays installed in the wallet.

Exports go to `output/parametric_wallet/<count>_cards_<clip>/`. They include
two separate print exports when a side-loading clip is selected:

- `wallet_print.3mf` and `wallet_print.step`: wallet, card lifter and clip
  assembly, with **four parts** and no loose trays. The aligned
  `wallet_pla.stl` and optional `wallet_tpu.stl` contain only this assembly.
- `magnet_trays.3mf`, `magnet_trays.step` and `magnet_trays.stl`: the
  **eight loose PLA trays**, kept flat in their existing print layout.

The directory also contains inspection-only `wallet_stowed.step` and
`wallet_raised.step` with dummy cards, individual part STLs and
`wallet_report.json`. The report lists the parts in each print export.
Import the wallet printing 3MF as one assembly and preserve its part
positions. Print the trays from their separate file. Assign the one named
TPU flexure to TPU 95A in the mixed version; everything else is PLA.
The two clip versions each need **twelve printed parts** across the two
files. A wallet without a clip has two parts and no tray export. The legacy
`caps` option keeps its loose caps in the wallet export. Regenerating a
directory without trays removes older generated tray files.
The stowed and raised inspection STEP files show the installed
carriers and sixteen magnet proxies; those magnets are excluded from printing.

With `--tracker-slot`, default export directory names end in `_tracker`
(for example, `output/parametric_wallet/6_cards_mixed_tracker/`). Existing
exports without the option use their original directory names.

Print upright as exported. The internal rocker starts on the bed. There
is no modeled support under the thumb button; use slicer-generated
support as needed. After cooling, gently free the captive lifter. Keep
slicer support and brim out of the pivot, cam clearances, arc slot and
face relief cuts. The horizontal pivot has short bridge spans that need
inspection in the slicer.

Checks cover all seven card capacities, the lifter's swept travel, actual
cam contact heights within the 0.001 mm profile tolerance, progressive early
rise, curved-profile pivot backing, larger stagger for fewer
cards, 0.76 mm stock positioned against the button-side wall, a supported
button neck, extended internal fingers and rounded thumb pad, rounded
outer edges, a clear card chamber and a solid front wall below the relief, both clip
mounts at 3/6/9 cards, relief through both broad faces, full-thickness
continuous side guides, stowed rounded card corners, lip engagement, room
for the corner heads to open, rounded exterior profiles, and
watertight named export parts. Catch checks
use rigid head positions to verify clearance; they do not simulate elastic
bending. This is a new mechanical prototype: card retention, sliding force,
pivot freedom, spring fatigue and print reliability need a physical trial
before treating it as a finished wallet.

Tracker checks cover the fixed floor, the low shield above the real lifter
sweep, open centre, side rails ending below the latch relief, finger
access through the full-height walls, no contact with the moving lifter,
stationary inspection positions, retention and removal clearance, different
tracker thicknesses, both clip mounts, and inspection proxies being excluded
from printing exports.
