# Football Life & PES 2021 AI Face Generator

> **Acknowledgements.** This app is based on the original PES 2021 AI Face Generator by AKralani: [AKralani/pes-2021-ai-face-generator](https://github.com/AKralani/pes-2021-ai-face-generator). Many thanks to the original author.

> **Alpha version.** Some features may not work as expected, and you may encounter bugs.

A local Windows desktop application that fits a photographed face to an existing PES 2021 head, bakes the photographs into its native skin texture, and installs the resulting player package through Sider 7 LiveCPK. The app takes the photographs and player ID in its main window.

**Verification status.** Real installed PES 2021 assets have passed native import, geometry editing, hair replacement, texture replacement, repacking, re-import, and isolated installation and restore tests. The project has no confirmed in-game appearance or animation test. [Validation record and in-game checklist](VALIDATION.md)

## Launch on Windows

Double-click **Launch Face Generator.cmd** in the project folder. It starts the packaged Windows application. You can also open **dist/Face Generator/Face Generator.exe** directly. Keep the executable alongside its `_internal` directory. The packaged build includes Python and Qt. The launcher's source fallback prepares a project-local Python environment if the packaged executable is absent.

For another machine, copy the entire `dist/Face Generator` directory to a writable folder. Run its executable and complete setup on that machine. Local models, game assets, photographs, and development fixtures are excluded from the distributable application folder.

The portable ZIP in `dist/FL-PES-2021-Face-Generator-Windows-x64.zip` contains this same application folder. Extract the archive before launching.

### Football Life support and automatic folder detection

The app works with Football Life (for example `SP Football Life 2027`, with `FL_2027.exe`) as well as Steam PES 2021. It looks for game folders on every drive (drive roots, `Games`, `Juegos`, `Program Files`, Steam libraries, and your Desktop, Downloads and Documents). A folder counts as a game when it has `Data\dt00_x64.cpk`, `Data\dt36_g4.cpk` and an executable. Football Life is preferred when both games are installed.

The Sider folder is found next to the game: its root or a direct subfolder such as `SiderAddons`. When several `sider.ini` files exist, the one whose `exe.name` matches the game executable wins, then the one whose `sider.log` is newest. In **Setup & library**, **Detect** fills both fields again, and choosing a game folder fills the Sider field. With no extra template source, setup also reads Football Life facepack archives in `download\` (`*_fa*.cpk`).

Download the ready-to-run build from the repository's Releases page: extract `FL-PES-2021-Face-Generator-<version>-Windows-x64.zip` and run `Face Generator\Face Generator.exe`.

### First launch

1. Review the detected game folder and active Sider 7 folder. Machines with several Sider installations may need a different selection. Pick the folder containing the `sider.ini` you use to launch PES.
2. Leave **Extra template source** empty to use configured LiveCPK face roots and the installed game's face archive. You can also select a facepack folder, a numeric player folder, a native face FPK inside that folder, or a CPK.
3. Choose an export folder and click **Run setup**. Setup checks hashes, runs portable Blender, opens the vision models, imports native assets, and builds the local hairstyle catalog. Internet access is needed on a fresh installation for tool and weight downloads.
4. Wait for **Ready**. Subsequent launches reuse the installed tools, models, template copies and embeddings. To extend the library, reopen **Setup & library** and select a source. Archive imports can be performed in batches.

To add the game's Edit Mode hairstyles, choose `Data/dt32_g4.cpk` under **Extra template source**. Keep the companion `dt36_g4.cpk` in the same game folder. The app fits each native hair mesh to a compatible stock scalp and assigns a default set of the game's hair textures. **Templates per source** controls the batch size. Completed batches are remembered. Open **Hairstyle → Change…** and choose **Edit Mode** to browse the results or search by asset code. Widths and accessories have separate entries.

Real-player templates use a complete native head and its referenced textures. The ordinary face CPK importer selects self-contained candidates. The directory importer accepts complete LiveCPK-style packages. The local extraction utility can also resolve named texture folders from an extracted real-face bank.

### Generate a face

1. Drop one or more JPG, JPEG, PNG, or WebP photographs into **Source photographs**. Include a clear frontal, neutral-expression photo of one person. Additional views should show the same person. Even lighting, visible ears and a visible hairline help.
2. Enter the **Player ID**. The optional name is saved in the export report. Use an existing player slot for in-game testing.
3. Click **Generate & Install Face**. The app selects a hairstyle, fits the native vertices, projects the photographs, regenerates native texture mipmaps, reopens the package, and installs it. **Generate Face** writes an export for inspection without installing it.
4. Drag the resulting 3D preview to rotate (or use the arrow keys, the ◀ ▶ buttons and the slider under it), scroll to zoom, or double-click to reset. Select **View source** to compare with the selected photo. **Open export folder** opens the generated result.
5. Restart Sider and PES to load the dedicated LiveCPK root. Inspect the selected player in Edit Mode.

**Likeness tips (0.1.3).** The sharpest frontal photo drives the face: views whose face is less than about half as wide are only used lightly, because averaging them blurs and ghosts the result. Smiling or open-mouth photos are detected automatically; their lips and teeth are not projected and they do not reshape the mouth or lower eyelids, so the native closed mouth is kept. A neutral photo with closed lips gives the best mouth. The photographed skin tone is carried smoothly onto the forehead, scalp, ears and neck, so there is no visible mask edge. A hair colour of #000000 now gives truly black hair.

**More hairstyles.** Setup imports up to **New hairstyles per source** (default 40) new heads from each game archive, including the Edit Mode hairstyle bank in `Data\dt32_g4.cpk` and the Football Life facepacks. Run **Setup & library** again to add more; hairstyles already imported are kept.

### Adjust face colour and soften the edges

After adding photographs, click **Adjust face colour…**. The editor previews the fitted head using your current hairstyle selection. Raise **Match skin tone** to bring the photographed face closer to the template's skin. To choose a reference yourself, click **Pick from template…** and sample the neck or ear, or click the colour swatch to enter a custom tone. Increase **Edge softness** to feather the jaw, forehead, and edges of the projected photo. **Brightness** and **Warmth** adjust the photographed face.

Toggle **Show original blend** to compare. Click **Apply**, then **Generate Face** or **Generate & Install Face** to bake the result into a new export. The source photos stay available for further edits.

### Change the hair on a generated face

**Hair colour and fit (0.1.4).** The *Change hair only* window now has a **Hair colour and fit** panel: 16 colour presets (blacks, browns, blonds, ginger, red, grey, white, blue), a custom colour, Brightness, Grey/silver mix, Size and Height. The strands keep their light and dark structure, so the result does not look flat. **Import more hairstyles…** adds up to 100 new heads per game archive to the library.

Click **Change hair only…**. The app uses the face from your latest result in the current session. After restarting, choose the saved export folder that contains `validation.json`. **Choose another export…** lets you switch players. Select a hairstyle and click **Save new export**. Check **Install in Sider** to install that version as well.

The app takes the player ID from the saved export and fits the new hair to its face mesh. It verifies the original face geometry and textures before saving a separate export. You can repeat the swap without the source photographs. Hairlines painted into the original skin texture remain visible.

The default texture size is 2048. The 1024 and 4096 settings affect the skin atlas. Input image detail and the native UV layout limit visible detail. Unseen parts retain information from the selected native template. A single photograph cannot establish their individual shape or appearance.

### Hair and materials

Automatic matching compares local templates with segmented photo embeddings, CLIP features, silhouette and colour. Its style labels are estimates. A modest initial library can return a visually different hairstyle. The log gives alternative player IDs when results are close. Use the hairstyle browser to search thumbnails by player ID, colour, length or estimated style. Select a bald template when one is present. Selecting **Automatic matching** returns to the default.

Advanced settings expose hair scale, vertical position, tint, and optional denoising and sharpening of small photos. Generate again to see an adjustment. Face and hair use a common deformation field on the matched native scalp. Skin, eyelashes, mouth and eye materials retain their game assignments. The app carries the photographs' visible eyebrows and facial hair through the projected skin colour. The game supplies shared eye and mouth resources where the template uses them. The current release inherits the game's eye-colour selection. Native material maps are reused and the base-colour texture is regenerated.

### Exports, installation and recovery

Each generation publishes a new directory under the selected export folder. It includes the game hierarchy rooted at `Asset/model/character/face/real/<ID>/`, a rendered preview and `validation.json`. The report identifies the source template and records local and shared references, the neck boundary measurement, and a relative hair-root displacement check. The preview uses base-colour materials and shared geometry when available. PES lighting and animation require a game test.

The installation goes to `<Sider>/livecpk/AI-Faces/Asset/model/character/face/real/<ID>/`. The installer inserts one highest-priority AI-Faces root in the active Sider section and backs up the previous INI and affected player directory under `<Sider>/.ai-faces-history/`. Other facepacks keep their own files. Original CPK archives are read-only inputs.

Enter the same ID, open **Advanced settings**, and use **Restore previous face** to undo one installation or **Uninstall face** to remove the managed versions for that ID. Once all managed installs have been removed, the original INI is restored when its contents still match the application's registered configuration. Later user edits are retained. Backups and removed versions remain in the history folder.

### Processing, performance and storage

The main window runs jobs in a separate process. The default Windows vision runtime uses CPU inference. Blender Cycles uses CUDA when available for library thumbnails and supports CPU rendering. Microsoft texconv encodes DDS textures. Local smoke tests exercised the RTX 4060 Ti and 8 GB configuration. UV baking works in strips. Geometry and texture checkpoints allow an identical interrupted job to resume. Cancel waits for a safe stage boundary.

The portable cache is `.local` in the project or standalone application folder. The `PES_FACE_HOME` environment variable can relocate it. It contains models, imported player assets, photo-analysis data, checkpoints, and job logs. Treat its contents as local user data when copying or sharing the app. The application performs network downloads only during setup.

## Source, tests and distribution

| Location | Purpose |
| --- | --- |
| `faceapp/native.py`, `package.py`, `texture.py`, `shared.py` | Native parsing, structure-preserving edits, package validation, FTEX conversion and game-shared preview resources |
| `faceapp/vision.py`, `registration.py`, `bake.py` | Photo preparation, local geometry estimation, surface registration and texture baking |
| `faceapp/library.py`, `styles.py`, `blender.py` | CPK and directory import, local template database, classification, ranking and thumbnail rendering |
| `faceapp/sider.py`, `pipeline.py`, `worker.py` | Transactional installs, backup history, checkpoints, cancellation and job events |
| `faceapp/ui.py`, `preview.py` | Dark Windows desktop interface and textured OpenGL orbit viewer |
| `scripts/setup.ps1`, `scripts/download_models.py`, `components.json` | Source environment installation, pinned downloads and SHA-256 checks |
| `scripts/blender_thumbnail.py` | Blender 4.5 background rendering |
| `requirements.txt`, `requirements.lock`, `Face Generator.spec`, `scripts/build.ps1` | Direct requirements, Windows dependency lock and executable build |

The development runtime is 64-bit CPython 3.13. From PowerShell in the source folder:

```powershell
.\scripts\setup.ps1
.\.venv\Scripts\python.exe .\scripts\download_models.py
.\.venv\Scripts\python.exe -m unittest discover -v
.\scripts\build.ps1
```

Set `PES_FACE_FIXTURES` to a directory containing two complete numeric PES face folders to run the native integration test on another machine. It also attempts automatic discovery. Set `PES_TEST_PHOTO` to a local portrait to include the full UI generation, installation, preview comparison and restore test after template setup. Integration tests explicitly skip when they lack their required assets.

[Research and technology selections](RESEARCH.md) · [Validation and in-game checklist](VALIDATION.md) · [Troubleshooting](TROUBLESHOOTING.md) · [Third-party notices](THIRD_PARTY.md)



### Faster setup (0.1.5)

Setup used to read every head completely, even when its hairstyle was already in the library (hundreds of "Reading native template" lines). It now reads only the hair files first and skips repeated hairstyles, remembers which heads it already checked, and renders all new thumbnails in a single Blender session instead of one Blender start per hairstyle.
