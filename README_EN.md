# Advance Design 3D Viewer

[🇫🇷](README.md) 🇬🇧

3D viewer for Advance Design models.

<img width="1920" height="1080" alt="image" src="https://github.com/user-attachments/assets/084a2d40-3d2b-4fa9-beca-dde87c08598c" />


## Features
- 3D visualization: 7 display modes (wireframe, hidden faces, full, sections with hidden faces or full render, 3D wireframe), thickness and eccentricity of planar elements, perspective or orthogonal projection
- Object selection (click, window selection, selection inversion)
- Model check: anomaly detection before analysis (missing connections, duplicates, overlaps, nearly collinear or too short elements, degenerate surfaces, missing or overlapping supports), filterable and exportable report (CSV, Markdown), semi-transparent 3D symbols by severity, adjustable thresholds
- Clip box: isolates an area of the model with a box you can move with the mouse, cut trace in a dedicated color
- Zoom window, standard views (front, side, top, isometric)
- Property extraction
- Automatic quantity takeoff
- Quantity takeoff by material
- Results on supports (ponctual, linear and planar), on walls (resultant forces) and on linear elements (diagrams)
- Linear elements: export results in .xlsx format
- IFC Export
- HTML export: a single file, viewable in a web browser, offline and without the viewer
  - Content: the model as displayed, or the selection after confirmation (no loads, results, grid or mesh; displayed load areas are exported)
  - Same navigation as the viewer (constrained orbit), view buttons with the same icons
  - Properties on click, hiding by type and by system (collapsible tree), resizable panels
  - Distance and angle measurements between nodes (snapping to the nodes of exported elements), dimension drawn in the view, values in the viewer's units
- Filter / Isolate elements,
- Save viewport into PNG file (HD, Full HD, QHD, 4K or a multiplier of the view size)
- Structural system tree, with selection/isolation by system
- Model status (mesh, finite element analysis, expertise)
- 3D scene lighting control
- Navigation mode: keyboard/mouse free-flight camera
- Minimap: 2D picture-in-picture view with camera position/orientation indicator (arrow at the edge when the camera leaves the map) and clip box footprint
- Application in French and English, light and dark themes
- Built-in help ("Help" menu): list of controls and shortcuts, update check

## Build

- Add the `--add-data "html_viewer/viewer.bundle.js;html_viewer"` option to the PyInstaller command (HTML export viewer).
- The `html_viewer/viewer.bundle.js` file is committed. The `cd html_viewer && npm install --ignore-scripts && npm run build` command is only needed to modify the viewer.

## Documentation
- [Version history](CHANGELOG.md)

## Latest version
[![GitHub release](https://img.shields.io/github/v/release/mooondark/ADViewer)](https://github.com/mooondark/ADViewer/releases)

**Note: this viewer requires the use of the Advance Design [API](https://github.com/Graitec-Group/advance-design-api)**

**A license is also required to use it, and AD2027 or higher must be installed**
