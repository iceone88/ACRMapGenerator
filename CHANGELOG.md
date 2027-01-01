# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). The version is in `pyproject.toml`.

## [Unreleased]

## [0.14.0] - 2026-12-31

### Added

- **Per-camera replay zoom out** (5 · Cameras): set the frame width from 8 to 20 m for a wider view; 8 m keeps the existing framing. The setting is saved per camera and applied to the game's replay camera by the builder.
- **Export .acrmgpack files** (#243): **Export .acrmgpack…** in 8 · Install, or `acr-map-generator pack`, puts the built stages
  you pick in one file (`.acrmgpack`), with their variants, credits, the location's logo and tile. Each stage needs its
  pacenotes. The aerial photo is left out where the ground is in the game's own textures, which makes the file much
  smaller. The file is signed with your own key, made in Settings or at the first export, with a password if you want
  one, and kept in the work folder's `.keys`: keep a backup of it (Settings, **Back up the key…**), as only that key can
  update your stages on the hub. Never share `.keys` or the backup: whoever has the key can publish stages as you. Your
  email is in the file only when you tick it. You choose whether ACRMG Hub gives the stages to everyone (as it is at first) or only to
  those who support ACRMG with a donation: they are then encrypted in the file. A file for
  everyone has your project's licence. One for supporters is for their own use (the new licence **Personal use only**)
  until you open it to everyone on ACRMG Hub, then it has your project's too. The export window names them. ACRMG Hub, an app of its own, installs the file: once it is written,
  **Share on ACRMG Hub…** opens it there to be shared, or says where to get the app ([format](docs/acrmgpack.md)). During the hub's beta, new locations there need approval first: write
  to hub@acrmg.com.
- **Log in to ACRMG Hub** (#243): Settings, **ACRMG Hub account**. The login is on the hub's own page in your browser, so
  the app never sees a password. The name shown can be changed there, and the account deleted. After the first
  login your author's key is registered as yours, so that the ACRMG Hub app can share the stages you export. A key that
  was stolen is reported there too: a new one is made, and your stages on the hub are signed again with it.
- **Living spectators, with sound** (3 · Props, Rally items; #344), on at first: the game's own crowd stands where the
  still figures stood. They move, follow the car with their eyes, cheer as it comes, react to a crash, and put up umbrellas in
  the rain; some film with their phone, some have a camera, a flag or a smoke flare; and each group is heard. They are
  dressed for the place's weather. Untick it for the still figures, if the game runs slower. Build and install a
  stage again to get them; ticking or unticking later needs only the install (`[rally] living_crowd`).
- **Ctrl+, opens Settings**, in every step.
- **Support** in the top bar, beside Log: a small box with Ko-fi and GitHub Sponsors, as in About.
- **Draw first, name it after** (#590): with no project open, **Draw a stage** in the panel on the left (or N) starts at once:
  find the place, click along the road, Done. Then the project is named, its country filled in from the line, and the
  stage goes into it; Cancel there comes back to the line. A route file or a project to open are under it. In a project with no stage yet, a card on the map has **Draw a stage**. **+ New stage** is
  now a button under the project's tree too, in every step that shows it.
- **The 3D view of 3 · Props shows the rally items as they are now** (#420), saved or not, without a build: signs, tape,
  barriers, vehicles and spectators stand on the last build's ground just as the next build will place them, and each
  change, By rules and Ctrl+Z show at once. With a variant picked, its own items on its own road. They are still changed
  on the map. 2 · Terrain's 3D view shows them too; the guardrails, trees and the ground are the last build's, as before.
- **The fields are filled with tall grass** (2 · Terrain, under Grass density): **Fill the green fields** (green crops,
  meadows) and **Fill the ripe fields** (yellow cereal), each its own box and on at first, as far as the near trees go
  (100 m from the road at most). **Up to the road**, on at first, brings that grass right beside the road; without it
  the first 2.5 m keep the roadside's own small plants only. Under it, one of two sizes: **Smaller near the road, taller
  farther away** (at first), or **Tall all over**, for a road with an overgrown verge.
  With the mouse over each box, a small picture shows the roadside as it leaves it.
  Where there is a land use map: France, Estonia and Spain. The game has more to draw:
  untick them if it runs slower. A stage built before gets them with its next build.
- **The app in French** (Settings, Language: Français).
- **Shrubs planted by hand** (3 · Props, Free props, Trees and shrubs; #604): bushes 0.5 to 3 m high, one with a click or a
  row with the button held down, one every 1.5 m at first, for a hedge right beside the road. From 1.2 m up they are
  solid; the car drives through lower ones. On the map they are olive squares standing on a corner. A row, of trees too,
  now keeps its distance however fast the mouse moves.
- **Concrete blocks along the road** (3 · Props, Road lines; #601): the white blocks of Spain's mountain passes (malecones),
  1.5 m long with gaps of 0.5 m, worn: the paint peeling, some corners broken off. Placed by hand, solid as a wall.

### Changed

- **Installing is faster with stages that have variants** (a reverse or a shorter drive): each install checks every
  installed stage, and that took from 18 to 74 s for each one with variants. With nine stages, four of them with
  variants, the check takes 18 s, not 175 s. It checks the same things.
- **Build writes the builder's level into the Stage IR** (#243), for the .acrmgpack files. The Stage IR of every stage made
  before is out of date once: the next Build writes it again, without downloading anything.
- **About shows the terms of use and the licences**: the terms open there, and each program, package and font the app uses
  is listed with its licence; open one to read its text. It was a link to a page on GitHub.
- **6 · Build shows how far more of the long steps are** (#662): its bar fills for the point cloud, the scenery and the
  canopy made from the point cloud, by their files, and for the Stage IR, by its parts (the log names the one it is at).
  A stage built before has its scenery and its Stage IR out of date once.
- **The Build of a long stage makes its terrain once** (#677). Over 3 million triangles it takes a coarser grid far from
  the road; the finer one was made in full first, only to be counted. The stage comes out the same.
- **The app's name in the top bar is one word**, ACRMapGenerator, as in the window's title.
- **The map tells which trees the game leaves out**: empty rings, with the reason on the mouse over (too close to the road,
  against a building, too far away). They looked like any other, also those over the road, which never were in the game.
  The legend counts them apart.
- **Trees are conifers or broadleaves by the forest map, in France and Spain**: in a wood the map calls conifer or
  broadleaf, its trees are of that kind. They went by their shape, which hardly tells the two apart in a dense wood: on two
  stages in France, 82 % of the tall trees in beech woods stood as conifers. Mixed woods, hedges and gardens still go by
  the shape, and so do other countries. A stage built before gets it with a new Build and an Update (one made without the
  land cover map: Fetch first). The Land cover view shows broadleaf forest in its own colour (#653).
- **The mouse over a props button's ▾ opens the list to pick from** (3 · Props): it showed the kinds first, and a click
  opened the list. A click on ▾ keeps the list open, and its search takes what is typed with the mouse over the map too.
- **A long list of props goes on in the next column**: ten kinds one under another at most, and the recent ones at the
  left of the others, not over them. The card with a kind's picture stands level with the list.
- **The weather's Auto goes by the latitude in a country it does not know**: Sweden's from 57°, Alsace's from 45°, Greece's
  below. It was Greece's in every such country, Poland and Canada too. The countries it knows keep theirs. A stage
  installed from another country with Auto may ask for an Update. With the mouse over Auto (the location's panel), a card
  says which region it picks and why.
- **The licences of a stage's design are explained** (the location's panel): a few words beside each in the list, and with
  the mouse over the field, a card on what each lets others do.
- **The two exports are together in the location's panel** (a click on the location's name in the tree, or a right-click on
  it): **Routes as KML**, from the top bar, to look at in Google My Maps or Google Earth, and **Project as a zip**, from
  Settings, to go on with in the app.
- **The window's title has the app's version**: ACRMapGenerator v0.13.0.
- **The top bar's texts are level with its buttons**: the project's line and the app's name sat a little higher.
- **The steps after Route wait for a stage**: 2 to 8 are greyed until the project has one, their tooltip says so.
- **Closing the app asks first while a line is being drawn**: it was lost without a word.
- **Enter in a new project's name makes it**; it was the same as Cancel.
- **Distances count from the start line**: 0 km on the elevation graph is the start, no longer the first point of the line,
  and so is every distance along the stage: with the mouse over the road, in the lists of surfaces, roadside and checks, on
  the map's marks and in the 3D view. The run-up before the start is less than 0. With a variant picked, from its own start.
- **The elevation graph marks the start, the splits and the finish with the map's own signs**, over the graph, and
  so does Pacenotes' timeline, with the stop. Both are a little taller, and their top edge can be dragged: one height for
  both, kept between runs. A double click on the edge puts the usual height back.
- **Square corners all over the app**: buttons, lists, cards, dialogs, the map's own controls and the 3D view's. Only the
  steps 1 to 8 at the top stay rounded; the map's round marks are round as before.
- **The fields to write in look alike** in every step: a thin line around them, as the lists to choose from.
- **8 · Install runs the builder's tools to check them**, and shows their versions (PowerShell, retoc, acr-mappings): one that
  is there but does not run is listed as missing. From the source tree, with retoc or acr-mappings to build, it also lists
  Rust and the C++ Build Tools, with the command that installs each.
- **The map shows which trees are conifers**: dark blue-green dots, broadleaves light green, olives, orchards and garden
  trees ochre. The map's legend counts each kind. The trees planted by hand have the same colours.
- **A new variant gets the corner cut poles** (1 · Route): a copy of the full stage's, or of those of the variant it is the
  other direction of. They are its own then, moved or removed in 3 · Props without a change to the other's.
- **The terms of use, for ACRMG Hub and for changes of the game** (TERMS.md, README, docs/licensing.md): the supporter
  option of ACRMG Hub (in development) is not selling and needs no permission. The terms may change with Assetto Corsa
  Rally's policy on mods and its licence agreement (EULA), which apply whatever these terms allow.
- **The game files made from a stage are not to be shared** (TERMS.md, README, docs): the `.pak`, `.ucas` and `.utoc`
  files hold the game's own assets and conflict with other mods. Share the stage's design
  or its Stage IR. Each stage's CREDITS.md says so too.
- **The 3D view opens sooner**: the page stands still for a fifth of the time while it makes a stage's ground, which
  looks just the same and takes less of the graphics card's memory, and what the view reads of a build is kept in the
  stage's `build/viewer` folder for the next time.
- **The 3D view no longer stops for a moment** at each turn of the wheel and each drag on a long stage: the ground and
  the trees are in pieces, and only those in view are drawn. With nothing moving, the graphics card rests: the view is
  drawn again only when something changes. A graphics card that falls behind draws the view less sharp while it moves,
  and sharp once it rests.
- **Changes to the rally items are quicker on the map**: the stage file is read once for each, not several times.

### Fixed

- **8 · Install could stop on a long stage** with "visuals road corridor: vista ... 1 over": a triangle of the distant
  ground was kept under a gap a point wide in the ground beside the road, and crossed the road.
- **4 · Pacenotes answers a change at once on a long stage**: each change of a call read the whole Stage IR again, a second or
  more on a stage with many trees, and twice that with a variant picked.
- **Snow on the trees of summer stages in the north** (Estonia, Finland, Sweden, Norway, Latvia, or Look: boreal): the
  spruces and the twigs under them were the game's Swedish ones, which have snow on them. They are now only on a stage whose
  road is snow or ice; the others get green spruces and pines, which the game can cover with snow in snowy weather. A stage built before changes with its next build.
- **Linux: no more GTK error at each start** where the app opens its window with Qt, which `--extra gui` installs. Where
  neither GTK nor Qt can be loaded, it says so, why, and what to install, in place of a traceback.
- **Linux: the window shows the version that is installed** (#606): after an update, or in another branch of the source tree, the window
  could still show the page of the version before, from Qt's or GTK's cache. The app clears it at its start, as on Windows.
- **7 · Menu, + Your own image… for the logo and the door banner failed with many files**: an image with a space, an
  accent, a parenthesis or an apostrophe in its name or in its folder's (`Screenshot 1.png`, `C:\Users\Ana López\…`) ended in
  "reading the image failed". Any name works now, WebP too, and an image whose extension is not what it is. A phone's photo
  is put in upright. A file that is not an image, or is damaged, says so by its name.
- **Low trees in northern forests are young spruces and pines too** (Estonia, Finland, Sweden, Norway, Latvia, or the
  boreal look): every tree under 8 m was a birch, even in a wood of nothing but spruces. Its kind now comes from the tall trees
  around it. Build the stage again to see it; no data is downloaded again for it.
- **8 · Install stopped on another stage built again since its install**, with a variant added or removed ("the spec's
  variants are not those of…"): no other stage could be installed or taken out until that one was installed again. The
  app now keeps what the game's menu needs of each stage as it is installed, a few MB at most. A stage whose project was deleted or moved
  no longer stops the others either, once installed with this version.
- 7 · Menu: a stage's picture chosen and not saved yet was lost when the stage or the location was renamed before Save.
- 7 · Menu: Save pressed while the logo's and the plates' previews were being drawn, just after an image was chosen, ended
  in "The previews could not be drawn", and they stayed so with another image.
- 7 · Menu: a 16-bit grey image came out nearly white as the location's tile or a stage's picture.
- **The map's buttons lay over the 3D view** after going between 2 · Terrain and 3 · Props with 3D on, and a variant
  picked there kept the road of the one before it.

## [0.13.0] - 2026-12-26

### Added

- **The builder's tools come with the installer** (#98): to put stages in the game, 8 · Install needs PowerShell 7 only, no
  .NET SDK, Rust or C++ Build Tools. The app copies the tools into the builder work folder, about 120 MB, and
  updates them there with each version. What you installed for them before is not used by the app any more and can stay. From the source tree the
  tools are built on your PC, as before. `acr-map-generator codriver-voice` needs no .NET SDK either.
- **Spain's 50 cm terrain and LiDAR point cloud, from files you download** (CNIG, 3rd coverage, #38, #63, #547): the
  CNIG's site gives them to a person only, so the app downloads nothing there. For a stage in Spain (Catalonia aside: the
  app has its data by itself), Fetch needs the 50 cm terrain for the whole road; a finished stage needs the point cloud too, as there are
  no trees or buildings where a file of it is missing. 1 · Route says how many of the files are there (3/5), and **Files to download…**
  names the folders they go in (the project's `_cache/terrain/` and `_cache/lidar/`), lists what is missing, the files with the most of the road first, and opens the
  site's search there in your browser. It counts a file put in its folder by itself, and has a **Fetch** button once the
  terrain is complete. Where the
  site has no 50 cm terrain yet, **Fetch with 5 m there** goes on after a warning: that is too rough for the shape of a
  road. A file added later makes the stage's data out of date, so the next Fetch takes it in.
- **Spain's 5 m terrain** (IGN MDT05, #38), which the app gets by itself, for the ground away from the road and the
  distance: the mainland, the Balearics and the Canaries. A stage in Spain made before needs the 50 cm files at its next
  Fetch, which makes its later steps again; to keep its 30 m terrain, put `sources = { terrain = "copernicus_dem30" }` in
  the `[terrain]` table of its stage file.
- **Canopy height in Catalonia and the rest of Spain**, made from the LiDAR point cloud: the Canopy view shows it, and the
  build knows where the road is under trees. A stage made there before is out of date at its next Fetch, which makes the
  canopy and the steps after it again, without downloading the LiDAR files still in its `_cache`. The road's line and
  heights stay the same in the stages tried; its measured width can change a little (about 10 cm). Edges drawn by hand
  are kept.
- **Fields, olive groves, meadows and forest in Spain** (#38), with Catalonia, the Balearics and the Canaries: Land cover on the map
  in 1 · Route and 2 · Terrain, and with the game's own ground textures a texture for each. From the
  land cover map SIOSE AR (IGN, 2017) with the crops farmers declared this year over it (SIGPAC); both CC BY 4.0, credited in the
  stage. Where the map has scrub, bare ground or a watercourse and the LiDAR has trees standing close together, it is
  forest. A stage in Spain made before gets it with its next Fetch and Build. Land use from a WFS that gives GML only, or an OGC API, can now be
  read for other countries too.
- **Quicker placing of the rally items by hand** (3 · Props, #420): what a tool puts is seen under the cursor, with its
  model and colour, and Shift with the mouse wheel turns it 15° a step (with Ctrl too 5°; Q and E now 1°, were 5°, and with Shift 15°) before the click, as it
  turns the one picked. The turn is kept from the road, so the next ones follow its bends. Ctrl+D adds another like the one
  picked, with its model, colour and turn. The tool's card chooses the model and the colour before
  placing.
- **Spectator groups that are not all alike** (3 · Props, #420): each one stands another way, in parties and not in
  rows, and Shuffle on its card changes it. Ctrl+D adds a group of as many people, standing another way.
- **A preferred car for Test play** (8 · Install): tick **Remember as my preferred car** under the car, and every project's
  Test play starts with it. Another car can be picked for once; it stays the preferred one until it is unticked. Without
  one, a project starts with the car it was played with last, as before.
- **A double click on a project's `.acrmg` file opens it in the app** (Windows, from the installer), and the file has the
  app's icon. With the app open already, its window opens the project in place of the one there, and asks first about
  changes not saved. Uninstalling takes the file type away and leaves the projects.

### Changed

- **A new stage's ground is drawn in the game's own textures**, no longer in the aerial photo: 2 · Terrain, **Ground look**
  starts with the regional style of the stage's country, and with its fields, meadows and forest where the app has a
  land cover map (France, Estonia, Spain). The photo looked stretched and blurred on banks beside the road. It is still in the same list.
  Stages made before keep the look they have.
- **Spectators placed by the rules no longer stand in two straight rows** (3 · Props, Rally items): each group is spread
  out its own way, some closer together than others. The groups' places and what keeps them safe are as before. Items
  already placed in a stage stay as they are until **By rules** is pressed again.

### Fixed

- 8 · Install, **Extract**, on a PC that never did it with the game's present version: it no longer ends as failed with
  `"SNO+" = "PM_SurfaceSnow": not in DA_PhysMaterialsMappingCommon`. The game renamed its snow surfaces, and the check is of
  a list for DiRT Rally 2.0's stages only.
- **The spectators were all in black** in the game (3 · Props, Rally items, #353): they wear the game's own 12 pairs of
  shirt and trousers colours now, and its four skins. Each keeps theirs when the stage is built again. Build and Update
  the stage to see it.
- **The builder's .NET tools (`acr-additive`, `acr-ref`, `acr-play`) are one `.exe` each**, no longer an `.exe` with about
  30 DLLs. What they make is the same. It was meant for PCs with Windows' Smart App Control on, which stopped
  `acr-additive.dll` (#573), but there an `.exe` built on the PC is stopped too, and the installer's tools are not signed
  yet: expect 8 · Install not to work on such a PC until they are (#98).
- **Distances with a variant picked are counted from its own start, the way it is driven**: under the mouse on the road
  and on the surface marks in 1 · Route, on the roadside in 4 · Pacenotes, 5 · Cameras and 6 · Build, and on the side
  roads and the stretches under trees in 6 · Build. They were the full stage's, so a reversed variant's went down towards
  its finish. A place before its start is less than 0.

## [0.12.0] - 2026-12-24

### Added

- **Poland's own terrain, canopy height and point cloud** (GUGiK, #550): 1 m terrain, and trees and buildings. Tried on
  one real stage, 1.7 km near Kraków. The servers seem to answer only from the EU (#548). Where they do not answer, a
  stage there is built from the worldwide terrain as before, and the Log says so. A request they are slow to answer is
  waited for up to 480 s, three tries in all, and the Log names it. The canopy height is asked for in as few requests as
  can be: its server can take minutes for each.
- **The canopy made from the point cloud where the canopy model's server fails** (#550): the Fetch goes on instead of
  stopping, if a point cloud with ground and vegetation covers the stage.
- **A country's servers are asked whether they answer from here** when the map is zoomed in there (from zoom 9) or a stage
  there needs them, for the sources that name theirs (now Poland's). The Log says what was found.
- **Variants of a stage: a shorter one, and the other direction** (1 · Route, under the stage chosen in Stages): listed
  beside the stage in the game's menu, as the game's own stages have them, each with its own length, calls, times, map and elevation. + Shorter adds
  one whose start and finish are dragged along the road on the map; + Opposite direction adds the stage driven from its
  finish to its start; Add its reverse, under a shorter one, adds that same part driven
  the other way, its start and finish already set. Each point stays on the road and goes only as far as the stage can be built, shown in
  green while it is dragged. Up to 10 besides the full stage, in one level: the ground
  and the scenery are built and stored once. Each one has its own rally day items, seen only when it is driven: the control
  signs and the canopy tent, the radio and medical points, the vehicles, the course marking and the chicanes. 3 · Props
  places them with the one picked in that list (By rules places them along it, facing its drivers; or by hand; Copy,
  on the Chicanes row, takes the full stage's chicanes beside its road, turned round and left for right on a reversed
  one), and 6 · Build uses them as they are; a new one has none until they are placed, and Build says so. The tape, the
  barriers, the parked vehicles and the spectators stand once for every one, changed with the full stage chosen; the
  marshals stand at the start and finish of the one chosen. Each one has its own replay cameras: when it is made it
  takes the full stage's beside its road (those the last build placed and those set by hand, and the places turned
  off), and from then on they are its own, moved, turned off or placed again in 5 · Cameras with it picked (#537). Each one's calls are changed in 4 · Pacenotes; a
  shorter one in the stage's direction keeps the full stage's changes too, but none outside its start and finish, and a
  shorter reversed one those of the stage's reverse (#539). The stage has one reverse at most. A new
  one never takes a removed one's name, nor the calls changed for it, nor its items (Ctrl+Z in 3 · Props forgets a
  removed one's changes). The list under the stage shows in 1 · Route, 3 · Props, 4 · Pacenotes, 5 · Cameras and 6 · Build, and the
  one clicked there is the one each of them shows, until another is clicked: its start, finish and splits under its row,
  its road on the map with the rest of the road faded, and with it what is not its own (the roadside, the trees and the
  rally items outside its road, the full stage's and the other variants' own rally items), and its part of the elevation
  profile. In 4 · Pacenotes' 3D one built is driven on its own road, either way (one not built yet in the stage's direction only, from its own start to its own end). 6 · Build shows its timed length, heights and start line as the last build made them, its Stage IR, and its
  road in 3D on the full stage's level; one not built yet says Build first, and Update builds the full stage and every
  variant. 2 · Terrain shows the full stage. The menu
  shows each one's own difficulty and road width, and 7 · Menu lists each one in a row of its own under its stage: its
  length, start, sectors, surface split, elevation, difficulty and road width, and whether it is built yet; they share
  the stage's pictures. Build once, then install again.
- **Test play** (8 · Install, by @aleixpg in #531): a button on each installed stage's row that opens the game straight at
  its service park, as a Free Practice, without the logos and menus. A dialog asks for the variant, the car, the weather, the start time and
  how wet (or snowy) the road is, filled in with the last choice (the variant kept for each stage, the rest for the
  project), so the same again is Test play and Enter. A stage out of date is updated first. The session is
  offline: no time is uploaded. Nothing of it stays in the game: the next start from Steam is the normal one. The cars
  are read from the installed game. After a game update that changes what this relies on, the game opens with its menus.

### Changed

- **8 · Install opens sooner**: whether the game is running is asked of Windows directly, without starting a program for
  it (about half a second each time).
- **Each stage has its own data layers** (the builder; groundwork for variants of a stage, #428): its route, timing and
  start are in a layer of its own instead of Hafren South's, with a second, empty one for its rally props, the pair each
  of the game's own variants has. Nothing changes in the game; stages built before keep working, and get their own
  layers when built again.
- **Closing without saving drops what is not saved** (#542): closing the app, or opening another project, with
  changes not saved asks Save, Don't save or Cancel. Don't save drops them all, Pacenotes', Terrain's (props, variants,
  cameras, trees, scenery) and 7 · Menu's too, which used to come back at the next open and go into the next Save. A
  project opened with such changes left (the app stopped or crashed, or an earlier app closed it) asks whether to
  restore or drop them.
- **7 · Menu and 8 · Install show their stages sooner**: each stage's files are read once every time, not several
  times (with 8 stages, 1.6 s less in Install and 0.6 s less in Menu).

### Fixed

- **The 3D view after driving** (Pacenotes, Build): once the car had been on the road, showing another stage (or a
  variant in Build) stopped with "o.material.map.dispose is not a function" and showed nothing. The car's mirrors have
  two materials, and clearing the view took them for one.
- **FINISH stays the last card** (Pacenotes, the drive's cards and the map player's): with a corner close to the
  finish, the FINISH card came before that corner's, as the finish is read 50 m before the line. The voice had them in
  order.
- **7 · Menu's road width is the stage's own** (#418): the table showed the template's 4.5 m for every stage, while
  the game's menu has had the width Build measures since #418. It is in a column of its own now, a stage built before
  #418 still marked as the template's.
- **A variant's start, finish and splits are its own in 1 · Route** (#529): with a variant open, the map showed the full
  stage's splits (3, 2, 1 on a reversed one; those inside a shorter one as if its own), while the build splits one with
  none of its own at 1/3 and 2/3; and a split added on the road went to the full stage. Now each row of the variants'
  list has its start, finish, stop and splits under it (those it takes from the full stage faded), the map shows only the
  open one's with the rest of the road faded, and a start, finish, stop or split clicked on the road (E) is that
  variant's; right-click removes a split of its own. + Opposite direction takes the full stage's splits turned round, as
  the game's own reversed stages do; + Shorter starts with none and says how to add them. A variant may have one split
  while they are added (the build leaves one alone out, as the full stage's), and the elevation profile under the map
  shows the open variant's road, the way it is driven, with its start, splits and finish.
- **Read them and Extract wait for what they need** (8 · Install, What the builder needs; #484): Read them is greyed
  until acr-mappings and the .NET SDK are there, and Extract until retoc, the .NET SDK, PowerShell 7 and the mappings
  are; the button's tip names the row to do first. Extract pressed before the mappings stopped with an error about a
  `C:\Dumper-7\...usmap` file nobody had been told about.
- **By rules on the vehicles keeps the security cars** (Props, Rally): the security car is placed by hand only, and By
  rules on the vehicles row removed the ones on the map without putting any back. It now replaces the ambulances and
  the intervention car only.

## [0.11.1] - 2026-12-21

### Added

- **The app in Spanish** (Settings, Language: Español), translated by @RAIV-esp (#445).
- **Errors in the Log** (Log at the top, or Ctrl+\`): an error the app shows at the bottom of the window is also
  written in the Log, with where it came from (file names and lines, no folders), so Log, Copy gives a bug report what
  is needed to find it. Before, it went only to a console the installed app does not have (#499).

### Fixed

- **An own image of the car's door banner is shown again as soon as it is chosen** (7 · Menu; #499): since 0.11.0
  it waits for the project's Save, and the editor moving and zooming it looked only at what was saved, so a new image
  seemed not to be taken.

### Changed

- **The car in the 3D view is a low-poly rally hatchback** (4 · Pacenotes, playing the stage): solid and blue instead
  of see-through red, with wide arches, a roof scoop, a rear wing with "ACRMG" on it, a front lip, a diffuser and
  lit headlights. A rally hatchback's proportions (3.57 m long, 2.23 m wheelbase), not any maker's design.

## [0.11.0] - 2026-12-21

### Added

- **A welcome card once after the app is installed or updated**: a thank-you, how to credit a stage you publish or
  show (the tool and the open data in the description, 📋 Copy credits in Build or Install), and a word on supporting the
  app (Ko-fi, GitHub Sponsors). It can be closed after a 5 second countdown and does not come back until the next
  version.
- **After a stage is installed, a short note** (8 · Install; #438): for 3 seconds, on crediting the stage in a
  video's, a stream's or pictures' description, with 📋 Copy credits in its row.
- **Credits for a video's description** (6 · Build and 8 · Install, 📋 Copy credits beside Credits; #438): the stage's
  credits as a few plain lines on the clipboard, to paste in a video's, a stream's or pictures' description: the
  stage, who made it, "Made with ACR Map Generator" and its link, the design's licence and the open data, short,
  then `#AssettoCorsaRally #ACRMG #ACRMapGenerator`. The full credit stays in CREDITS.md.
- **Canopy tent** (3 · Props, Start, finish and STOP; #448): the game's white canopy tent of a control, drawn 1.3
  times as big (4.2 m square, 3.9 m high), so the desk and its marshals fit under it. It comes with the start and STOP signs: placing them by rules puts one over the desk at the STOP, on the
  right edge of the road, as the game's own stages have it; none at the start, where the game has its own start and
  the service park beside it. More by hand anywhere (the map's Control signs tool). As in the game, the car hits
  its legs and goes under its roof. Stage file: `kind = "canopy_tent"`. A stage whose signs were placed before has no
  tent until you place that group by rules again (it places its signs again too).
- **Safety netting** (3 · Props, Road lines; #448): the game's orange safety netting along the road, drawn by hand as
  the tape, 1.8 m beyond the edge unless you set it. A wooden stake every 6 m, each leaning a little its own way, the
  netting tied 1 m up and hanging to 0.2 m, as in the game's own stages. The car knocks the stakes over and the netting
  with them. Stage file: `[roadside]` run `kind = "safety_net"`.
- **Straw bale, and bales standing on end** (3 · Props, Chicanes and bales; #448): the game's round straw bale, as in
  Alsace's fields, by hand anywhere, on the road too, solid as the other bale. Both bales come lying on their side or
  standing on end, each its own tool, and a bale's card switches it between the two. Stage file: `straw_bale`,
  `straw_bale_standing`, `hay_bale_standing`.
- **Print the pacenotes** (4 · Pacenotes, Print…, A4 or A5): the stage's calls as a co-driver's pacenote book, in
  the notation and with your edits, one call per line with the distance to the next corner after it, START and
  FINISH, the km of each corner and room to write. The print dialog prints it or saves it as a PDF
  (`<location>-<stage>-a4.pdf`). The page does not turn between linked corners. The title is set in Barlow, now
  shipped with the app (#475).
- **A note before the stage** (4 · Pacenotes, under Print…): your own note for the stage ("wet patch after the
  fence"), printed under the header of the pacenote book. It is kept with the stage's pacenotes (`"memo"` in
  `<stage>.pacenotes.json`), the same for every version, and like the calls it waits for Save (#475).
- **The 3D view shows Ground look** (6 · Build, 3D): the ground in the colours of the game's own textures (2 · Terrain,
  Ground look), not the aerial imagery: grass, banks and rock by their slope, the verge and the ditches, the land cover
  map's fields and forest floor. Plain colours, so the ditches, walls and the rest beside the road stand out. The
  legend's "ground" buttons switch between "aerial" and "game"; the view starts as the stage's own Ground look setting.
- **A difficulty of the stage's own in the game's menu.** Build estimates it (1-10) from the stage's pacenotes: tight
  corners and corners per km, more on snow, on a road whose surface changes and on a narrow road. Fitted on the
  game's own stages, seven of nine exact and all within one step. The location's is the mean of its stages'. 7 · Menu
  shows it, with its inputs; stages built before keep the template's 7 until built again (Build, then Install) (#415).
- **The stage's own road width in the game's menu.** The stage selection's "Road Width" is the median width of the
  stage's timed road, measured by Build, instead of 4.5 m on every stage. The game's own stages show widths set by
  hand (4.3 to 8 m); a measured one is often narrower. Stages built before keep 4.5 m until built again (Build, then
  Install) (#418).
- **7 · Menu: your own location tile and stage pictures.** Choose an image for the location's card on the main menu
  and one for each stage (PNG, JPG, WebP, SVG, BMP, GIF or TIFF, any size). The stage's backdrop, banner and lobby
  picture are all cut from its picture. Frames show what the game will show of it: drag them, zoom in, and see each
  one beside it. The images are kept in the project (`tile.png`, `<stage>/<stage>.art.png`) and where they are cut in
  the project and stage files when the project is saved (Save, or Discard to drop them). The wheel zooms once the image
  is clicked, so scrolling the page past it does not. Install marks installed stages out of date when one changes, and
  without them the template's (Wales') pictures stay. An older app cannot open a project or stage file that keeps where a picture is
  cut (#457).
- **The location's info box in the game's menu** (7 · Menu, #413): the project's description, who made it, "Made with ACR
  Map Generator" and the open data's credit, short (the full one stays in each stage's CREDITS.md). Until now it held
  only the data's credit, and of one stage: the same text goes with every stage of the project now. A change to the
  description or the author makes the installed stages out of date.
- **7 · Menu: the location logo's style.** Pick one of eleven styles for the location's logo in the game's menus, each
  shown with your location's name (charcoal and gold by default). It is kept in the project file; install again to see
  it in the game. A location with a `logo.png` of its own keeps showing that (#424).
- **7 · Menu: your own image as the location's logo.** Choose an image (PNG, JPG, SVG, BMP, GIF or TIFF) from the
  dashed plate at the end of the styles: it is kept in the project's folder as `logo.png` and put in the rally plate,
  in a frame of any style's colours, with or without the ACRMG band. Clicking a style's tile uses that style instead and keeps the image for later. Drag it to move it, zoom it in or out, turn it, pick
  the colour behind it and write "RALLY" and the location's name over it in white or black; or, unticked, fit it as it
  is. The preview shows it as the game
  will, and Remove goes back to the generated plate. Install marks the installed stages out of date when the logo or
  how it is shown changes (#424).
- **7 · Menu: your own logo kept as a template.** Save as my template… keeps the image, the style and how it is
  shown under a name; it is listed after the styles in every project, used for a location with a click and deleted
  from its tile (#424).
- **Rally plates on the cars.** Your location's banner now sits beside the race number on the car's door, and its
  round sticker on the car, instead of an empty plate: the logo's style with RALLY and the location's name. 7 · Menu
  shows the door plate and has its border on or off. Install again to see it in the game (#424).
- **7 · Menu: your own image on the car's door banner.** The door banner can have an image of your own, apart from
  the logo: moved, zoomed and turned on the door plate's picture as the logo is, with the ACRMG band, RALLY and the
  name in white or black, a background and the frame's colours to pick. The round sticker is the location logo as it
  is, your own logo too. Install again to see it in the game (#424).
- **7 · Menu: what the game's menu will show.** The step lists, read only, what the menu will carry for the project,
  worked out from the Stage IRs as Install does: the location's name, flag, surface split and info box text, and for
  each stage its length, start, sectors with their length and surface, surface split and elevation. The values that
  still come from the template the builder copies (the difficulties, the road width, the menu's pictures) are marked
  as the template's. A stage not built yet is measured at Build (#414).
- **Barbed wire net** (3 · Props, Road lines, #441): the game's field fence from its Saverne stage, square wire netting
  with one barbed strand on top, 1.2 m high, in 4 m panels on squared wooden posts, placed by hand along the road
  like the wire and wooden fences. Stage file: `kind = "barbed_net"` runs.
- **Barbed wire fence** (3 · Props, Side props, Road lines, #441): the game's own barbed wire, three wires strung along the road
  between crooked branches or wooden posts (Poles, on its card), each leaning its own way, as far from the road's edge
  as you set. With the game's meshes placed by reference (the default) it is the game's breakable wire, and the car
  knocks it down with its posts; otherwise it is a single wire on the posts.
- **A link to Assetto Corsa Rally's licence agreement (EULA)** in TERMS.md and docs/licensing.md: the game's own terms govern whether and
  how stage mods may be distributed.

### Changed

- **Hay bale is now called Wrapped bale**, dark grey on the map, its card and in the 3D view: it was always the game's
  wrapped silage bale from Wales, which the game draws dark, not a straw one (#448). Stages with `hay_bale` are as they
  were.
- **The app's icon in stronger colours**, so it reads in the taskbar and at small sizes: the same
  map and tulip, the call in fluorescent orange, written 3R (grade first, as the pacenote notation writes it), and
  the tulip's road ending at the map's edges.
- **7 · Menu: the logo and the door plate wait for the project's Save.** The style, your own logo and how it is shown,
  the door plate's border and image, and a logo template used are kept when the project is saved (Save or Ctrl+S, or
  Discard to drop them), as the menu's pictures are; until then the menu shows them as they will be and install uses
  what is saved. The logo's preview zooms with the wheel once it is clicked, so scrolling the page past it does not.
- **Build comes before Menu.** The steps are now 6 · Build, 7 · Menu, 8 · Install (Ctrl+6 and
  Ctrl+7 follow): the menu shows what Build measured (each stage's length and sectors), and what you
  set there is used by Install.
- **The location's logo in the game's menu**, when you give none of your own, is a new rally plate: charcoal with a gold
  rim, a map behind "RALLY" and the location's name in white (#424). A long name is made narrower, never smaller. One
  squeezed below 80% of its width gets a warning in the install's log, suggesting a `logo.png` of your own. Install
  again to see it.
- **Credit in videos, streams and pictures** (TERMS.md, #449): when you publish a video, a stream or pictures of a
  stage made with an official build, write "Made with ACR Map Generator" with the repository's link and the open
  data's attribution from the stage's CREDITS.md in the description. README and docs/licensing.md say the same, and
  each stage's CREDITS.md says it under "Sharing this stage" (Build or Install again to update it).
- **The terms of use, made clearer** (TERMS.md, README): the app is free under them; a video earning money needs
  the credit as well; the open data's attribution is in the stage's CREDITS.md and owed in videos too; a shared
  stage design keeps its licence, as well as its authors.
- **The pacenote notation** (4 · Pacenotes: the list, the map's labels, the cards, the legend and the grade list):
  `/` for into (was `→`), `^` a crest and `^^` a jump, `~` / `~~` bumps, `KNS` / `KNSL` kinks, `SQ` square, `SUD`
  sudden, `CHQ` chicane, `BR` / `HvBR` / `HBR` brake, heavy brake, handbrake, `SD` slow down, `FLO` flat out, short
  forms for the long words (`! IN` caution inside, `NAR`, `DT`, `RK`, `ON GRV`, ...) and places and things in
  capitals (`JCT`, `BRG` bridge, `@JCT` at, `AFT JCT` after, `ARND BALE` around, `UND BRG` under). A word said before the corner
  takes the same short form as after it (`SD 2R`, not `Slow Down 2R`). The wiki's Pacenotes page lists them. The
  calls the game says are the same.

### Fixed

- **A snow stage's location is a rally, not a circuit** (8 · Install; #419): the game's menu took the location's
  discipline from Livigno, the game's snow circuit, which the builder copies a snow location from. Every new location
  is now a rally. Install the stage again to update it.
- **A stage renamed since its Build no longer shows its old name.** 7 · Menu listed the name the stage was built
  with, a stage the project no longer has, and Install put that name in the game. Now 7 · Menu shows the stage's name
  and says it was built as the old one, and 8 · Install asks for Build again (only its last step reruns) before
  installing it.

## [0.10.1] - 2026-12-19

> [!WARNING]
> **Your installed stages are taken out of the game, and you install them again.** Their names in the game's tables
> now start with `AcrMg` (#433), because the old ones can clash with other stage mods. When the app starts, it asks to
> take the old ones out; nothing is installed until they are out. Then install each project's stages again in
> 8 · Install. Your personal records and times on them start fresh.

### Added

- **The stage's own start in the game's menu** (6 · Menu, #412): its latitude and longitude where the timing starts,
  instead of a place in Wales on every stage. Install again to see it.
- **The project's name in the licence notes** (README, TERMS.md, docs/licensing.md): the code licences don't cover
  the name "ACR Map Generator" or its logo, so a modified version you distribute uses a different name.

### Changed

- **The stages' names in the game's tables start with `AcrMg`** (#433): the stage `AcrMgCorsicaSS8`, its location
  `AcrMgCorsica`. A row name is a table's key, so a stage or location of another stage tool (or the game's own) with
  the same name clashed with ours. Stages installed before keep the old names, so when the app starts (and when
  8 · Install opens) it asks to take them all out of the game at once, every project's; the other stages stay
  installed. Nothing is installed until they are out: the install would put them back beside the new ones. Then each
  project installs its stages again; the Stage IRs need no new build. Personal records and times on those stages start
  fresh, because the game keeps them by the stage's name. A project named like one of the game's locations (e.g.
  "Wales") now has a location of its own beside the game's.

### Changed

- **After updating, every installed stage shows out of date** ("the menu's info box changed"): install them again to
  give their location the new info box (#413).

### Fixed

- **The menu's sectors of a tarmac or snow stage** showed gravel: each sector has the stage's surface now (6 · Menu, #411).
  Install again to see it.

## [0.10.0] - 2026-12-18

### Added

- **5 · Cameras**, a new step: the replay's cameras on the map, each with the road it films and, in red, where the car is out
  of its sight. Drag one to move it, put it on the other side or at another height, or turn it off: the others are placed
  again round it at once. Play takes the car along the stage, on the map or seen from the camera in use, zoomed as the game does.
  What is set by hand is kept on Save (`[replay]` in the stage file); then Update in Build and in Install. Menu, Build and
  Install are now 6, 7 and 8 (Ctrl+6 to Ctrl+8).
- **Crests and jumps in the automatic calls** (4 · Pacenotes): found from the road's heights and the speed a car has
  there, "right 4, over crest" in a corner and "crest", "jump, maybe" or "jump" on a straight. They can be changed,
  moved and removed as any call; words chosen by hand stay, and nothing is added near a crest called by hand. Calls
  changed by hand before this version stay as they were: Generate new makes a version with them.
- **The gentle bends in the automatic calls** (4 · Pacenotes): 6s, flats and kinks, until now nearly all left out.
  Checked against the calls of the game's own stages: 90 of 100 of their 6s are found, from 22. Which of them
  is a 6 and which is flat is the co-driver's taste, in the game too. As with crests, calls changed by hand before stay
  as they were.
- **Versions of a stage's pacenotes** (4 · Pacenotes): a list above the calls. Generate new makes one with every call as
  the app finds it on the road, Copy this one starts from the calls in use; a click changes between them, on the map, in
  3D and while driving. Each is changed on its own and has its own name; all are saved, and Build uses the one in use.
  An older app (0.9) that saves the pacenotes keeps only the one in use: the others are lost.
- **Pacenotes' 3D view plays the stage** (4 · Pacenotes, 3D): the bar of Drive is there too, a car runs along the road
  with the calls shown and read, and the view goes along with it, turned and zoomed with the mouse as you like. Going
  between Map, 3D and Drive, it plays on from where it is. The 3D view of the other steps stays without it.
- **Dirt roads: four new looks for a gravel road** (1 · Route, 2 · Terrain): light packed dirt, dirt mixed with small
  stones, a dark brown forest road and red-brown clay, for the whole stage or a stretch of it. The game has no dirt road of
  its own; these are drawn with its soil textures. Each has loose stones that suit it, fewer than gravel (Loose stones
  sets how many): Greece's pale patches on light and stony dirt, Wales' grey single stones on dark dirt, the same in a
  warmer colour on red dirt. A gravel ditch beside one is drawn in its soil, not in grey gravel. A look changes only how
  the road is seen: it drives as the gravel it is set on. Choose it in the look menu beside the surface, under Dirt (in a
  route file: `GravelFine dirt`, `dirt_stony`, `dirt_dark` or `dirt_red`), then Build and Update the stage.
- **The surface lists say what each surface drives like** (1 · Route, 2 · Terrain, side roads): "GravelHard · firm gravel, as
  in Wales", "GravelFine · loose gravel, a little less grip, as in Greece". The surface is the physics; the look beside it
  only changes what is seen, and the two columns now say so: Physics and Look only.
- **Loose stones on gravel roads and along asphalt**, as many and of the sizes the game's own stages have. On gravel in
  Greece's two looks (`greece`, `elatia`): patches of small stones, many along the road's sides and few in the middle. On
  gravel in Wales' look (`wales`): single stones along the sides and in a ridge between the wheel tracks. Along
  asphalt in Alsace's two looks (`alsace`, `alsace_dark`): single stones where the asphalt ends, for long stretches on
  both sides. To drive over, nothing to hit. A stage with such a road gets them at its next Build.
  Loose stones (2 · Terrain, under Road surfaces) sets how many: 100 % as the game, up to twice that, or none.
- **Fields, meadows and forest in the game's ground, in France and Estonia** (2 · Terrain, Ground look, #360): with the game's own
  textures, each field, meadow, forest floor, yard and bog has a texture of its own, where one grass covered all. A tick
  box turns it on and off, "Fields, meadows and forest as on the map". It is on for a stage whose ground is set to the
  game's textures for the first time; in a stage set up before, tick it. Build once, then install again. In a country
  without such a map the box is struck through, with the reason in its tooltip. Every stage asks for Build once after the
  update; without a map it comes out as before.
- **Land cover on the map, in France and Estonia** (1 · Route and 2 · Terrain, #360): what the ground beside the road is, in colours
  with a legend: fields, meadows, forest, scrub, yards and wetland, from the country's own maps: ETAK in Estonia,
  IGN's BD TOPO with the farmers' declared parcels in France (Corsica included). A field is green or ripe by its colour on
  the aerial photo, a vineyard grassy or bare between its rows. Stages in both countries ask for Fetch once. Where the map's server does
  not answer, Fetch goes on without it, and offers it again once the server is back.

### Changed

- **The start, splits, finish and stop on the map** have the icons of a rally's stage maps: a flag on green, the splits'
  numbers on white, a chequered flag and STOP on red, all of one size (the stop was larger than the finish beside it).
- **The game's ground without hard lines** (Install, for a stage in the game's own textures): fields, meadows, forest floor and
  banks run into each other over some metres instead of ending at a line, with patches of grass in them, and are as bright as on
  the game's own stages: the grass about a third darker than before, not pale and shiny. Rock and the verge still end at a line.
  Driving is the same. Install again to get it. It is heavier on the graphics card: if the game runs slower, untick "Textures run into
  each other" in Advanced settings (`mixed = false` in the stage file) and install again.
- **Export KML is made to be shared** (Google My Maps, Google Earth): it writes a KMZ with the icons of a rally's stage
  maps (a flag on green, a chequered flag and STOP on red, the splits' numbers), and no longer the surface tags. Every
  stage is a thick orange line, whatever its colour in the app; its description and its start's tell the stage's name,
  length, surfaces and author (name, email, site), and the map's description lists all the stages. A stage with no
  splits of its own shows the two the build gives it, at 1/3 and 2/3. A plain `.kml` can still be chosen, with Google's
  pins in place of the badges. A project made from the file takes its surfaces from OpenStreetMap: to pass on a project
  whole, use Export this project (Settings).
- **Ground look: one list** (2 · Terrain, #340): the aerial photo, or the game's own textures in a regional style. Wales, Alsace,
  Monte Carlo or Greece sets the grass, banks, steep faces and verge together; the one for the stage's country is marked. The single
  textures, their size, the slopes, patches and seed are in Advanced settings, now right below it. Stages already set up keep their look.
- **No ditch at the start**: from where the car starts to just past the start line a roadside (Terrain) leaves the ground beside the road level,
  so the marshals there no longer lean. A ditch placed there by hand is left out too. Build the stage again. The marshal
  who starts the car no longer stands in the road to the ankles (Update).
- **Dust and tyre marks on light gravel** (looks `greece` and `elatia`) are those of the game's Greek stages, not Wales'
  dark mud (#345). A stage whose gravel is in both a Greek look and Wales' gets those of the longer part. Build the mod
  again (Update).
- **Wheel lines in hairpins** run round the bend instead of turning in sharp corners. Build the stage again.
- **The road's edge** is worn into the ground, as on the game's own stages, instead of a straight line between road, verge
  and ditch (#273): asphalt ends in loose stones, then the ground beside it; gravel thins out into it on a ragged line,
  a gravel ditch's outer edge too, and the ditch's gravel runs out along the road where it begins and ends. The band of
  gravel along the verge is no longer drawn beside such an edge. Grass, earth and rock meet along smooth lines too.
  Build the mod again (Update).
- **Where asphalt changes to gravel**, the two meet on one ragged line across the road, as on the game's own stages,
  instead of mixing in round patches over 30 m.
- **Plants right beside the road**, as on the game's own stages: a dense band of small plants in the first 2.5 m, small
  at the road and larger further out, half as many or fewer beside gravel. They grow in earth ditches too, which were
  bare, and every plant stands square to its slope. Grass density thins them as it does the rest. Build the stage again.
- **Up to 400,000 grass clumps** (was 200,000). A stage with more is thinned evenly, rather than losing all the grass far
  from the road.
- **Surface and look told apart** (2 · Terrain, Road surfaces): pointing at a stretch's two lists now says what each changes.
  The surface is how the car drives, with what that surface is like and which of the game's stages have it; the look is only what is seen.

### Fixed

- **The LiDAR pictures under the route are drawn once** (2 · Terrain): each time a view was turned on there, each of its
  pictures went on the map twice, one over the other, so a see-through view looked stronger than it is.
- **Light seams on the service park's pad** (8 · Install): where two of the ground's textures meet on the levelled pad
  and the slope round it, the light broke along the line between them. Update the stage in Install to get it.
- **The false holes in the terrain data are filled** (2 · Terrain). Catalonia's LiDAR terrain (ICGC) has points far under the ground:
  single cells over 700 m down and, on Perafort SS8, a shaft 10 m wide and 130 m deep 24 m from the road, where the
  aerial photo shows whole ground. They were built as they were, in what is seen and in what the car hits. A hole closed
  all round and far deeper than it is wide is now filled from the ground round it; cliffs, gorges, hollows and ditches
  are left as they are. The next build of a stage already fetched does it with no download (SS8: 7 s, once) and
  makes the steps that use the terrain again; a stage with such holes has to be installed again.
- **Where the camera changes are** (5 · Cameras): the panel says whether the changes made there are not saved yet,
  saved but not in the last build, or in it, and so what is left to do to see them in the game (Save, Build, Install).
  Until now only the status line said it, once, and a change could look as if it were in the game when the stage had not
  been built since. Build the cameras, under the cameras, places them in the Stage IR now, as Build does.
- **The replay's cameras** (#2): the cameras beside the road show the car along the whole stage, one about every 150 m,
  following it and zooming with it. They stood where the game's Hafren South has its road, hundreds of metres away and under the
  ground. Build places them where trees, houses, walls and banks leave the car in sight (a step of its own, `replay_cameras`,
  some seconds; its log says on how much of the road). Update a stage in Build, then in Install, to get them; one only updated
  in Install gets cameras placed by the ground alone. A camera stands 2 m from the road's edge as the builder measures it,
  which on a widening is further than the edge's points: one 1.8 m from it there stopped the install ("1.8 to 5.0 m from the
  road's edge"), and the game kept the stage as it was, with Hafren's cameras.
- **A failed install says why** (8 · Install). When the builder stopped a stage, the app said only "build failed (exit
  code 1)", and the builder's report, written before its checks, looked like a good build. Now the message and a line
  under the stage's row give the builder's own words, e.g. "SS1: install failed — replay cameras: 1.8 to 5.0 m from the
  road's edge (needs 1.9 to 60 m: camera 5 at 1.8 m, from 620 m)", and say that the game still has the stage as
  installed before (or that nothing went into the game). The log keeps all of the builder's output.
- **Update after an update of the app** (8 · Install): the step did not see that the builder had changed, and a stage had to
  be removed and installed again to get what is new in it. Such a stage is now out of date, "the builder was updated",
  with Update on its row. The first time, that is every stage installed before this version; those left as they are still run.
- **The game closed** (8 · Install): the page sees the game open or close by itself, within seconds, and the buttons with it.
  Until now the step had to be left and opened again.
- **Update and Install while a build runs** (8 · Install) looked ready, but only gave an error: they wait, as do Build and Fetch during an
  install. After the build the list of stages is read again.
- **Crowd barriers and fences hung in the air** where the ground beside the road is shaped, up to 14 cm at the start:
  they stood on the land as it was before. They now stand on the ground as it is built, crowd barriers with both feet on
  it. Build the stage again.
- **Notches in the road's edge** at some places along a stage, up to 0.7 m deep: wherever the road crossed into the next
  1024 m square of the ground, its edge, the gravel strip and ditch beside it and the painted lines had a step, and the
  ground at the edge a small bump. They now run on as elsewhere. Build the stage again.
- **Jagged edges of side roads, junctions and widenings**: they went in steps of half a metre to a metre. Now they are
  smooth lines, round where a side road meets the stage's road. And where the road goes on before the start of the line or past its
  end, there is no piece of verge or ditch across it any more. A stage gets them at its next Build.
- **Gravel far wider than the road**: where fields are as bright as the road to the LiDAR (all of a stage in Estonia,
  parts of others on gravel), the ground up to 7 m either side of the road's middle was taken for road, with a jagged edge. There the
  road now has its measured width. A stage gets it at its next Build.
- **Orange posts in place of trees** ([#327](https://github.com/icq4ever/ACRMapGenerator/issues/327)): a tree planted by hand
  close to the road, its branches over it, was drawn as a bare orange post. It is now the tree. Build the mod again
  (Update).
- **Call cards left on the screen**: the cards of Pacenotes stayed over the other steps when one was opened while the
  stage was playing, and over Build's 3D view.
- **The playback bar in a small window** went past both sides of the 3D view: it now fits.
- **The map and the elevation profile beside the stage file** (1 · Route): opening it left them drawn at their old width, and
  closing it could leave their right side empty. They are drawn again at their new width.
- **Route's lists line up**: the distances and surface tags of Surfaces and Timing have the size of those of Checks, in one
  column with them, and in Checks the distance stands closer to its marker.
- **The stage package export** (`[export.package]`) stopped with "'tuple' object has no attribute 'round'" since the
  road's two edges can be drawn by hand. It is written again, with the road's whole width at each point.

## [0.9.2] - 2026-12-16

### Fixed

- **"Read them" for the game's mappings** (7 · Install, [#341](https://github.com/icq4ever/ACRMapGenerator/issues/341))
  stopped with "is not the build the signatures were verified on" on the game's current version (0.7, build 26756580),
  so a first install could not go on. The mappings are now read whatever the game's version, and checked right after
  by reading the game's own files with them; those that fail the check are not used.

## [0.9.1] - 2026-12-16

### Added

- **Tape along the road** (3 · Props, Side props, Road lines): the rally day's red and white tape on its poles, in two
  clicks along the road. It runs as far from the road's edge as its card says, 0 to 3 m (1.8 m unless changed), in red and
  white, all red or all green.
- **How far from the road, before drawing**: the tape's, fences' and crowd barriers' card opens with the tool, so the
  first one already stands where you want it. A click on one placed still changes it.
- **Theme** (Settings): light, dark, or as the system has it, as until now unless you choose. It changes at once.
- **About links to Ko-fi and GitHub Sponsors**, for those who want to support the tool.

### Changed

- **Settings' header stays while the rest scrolls**, with the language and the theme at its right.
- **The light colours are calmer**: a blue-grey instead of white and bright blue, and a softer orange on the buttons that
  wait for work. The dark colours stay; the checkboxes are in the app's blue in both.

### Fixed

- **Calls changed by hand could not be read on a light background** (4 · Pacenotes): the list had them in yellow on
  white. They are brown there now; on the dark background they stay yellow.
- **Build and Install on an older CPU** ([#328](https://github.com/icq4ever/ACRMapGenerator/issues/328)): on one without
  AVX2 and BMI2 (before about 2013, such as a Xeon E5 v2 or a third generation Core i7) they stopped with
  `0xC000001D`. The Oodle library they used, which unpacks the game's files, does not run there. Another one that does, already
  on the PC for another tool, is used on these CPUs.

## [0.9.0] - 2026-12-16

### Added

- **Start, finish and stop in Props** (3 · Props): their badges as in Route, held up on a pin over the signs that
  stand there, its foot on the road's centre line, with a box of their own in the map's legend to hide them.
- **Spectator groups** (3 · Props, Free props, Spectators): one click puts eight spectators with the tape in front of
  them, facing the road. A click on the group opens its card: how many people (4 to 30), where they look, one more like
  it, or Split, after which each person and the tape are on their own. The group is dragged, turned (its handle, Q and
  E) and removed as one. By rules puts its spectators in such groups too (those placed before are still one by one:
  press it again). In the stage file: the same `group` number on its `spectator`s and `tape`.
- **Trees planted by hand** (3 · Props, Free props, Trees): a click plants a broadleaf tree or a conifer, and the button
  held down and moved plants a row of them; the right button moves the map meanwhile. The tool's card sets how high and how far apart; a tree planted is dragged to
  move it, a click opens its card (kind, height), right-click removes it. They are built as on the map, also where a
  country has no open LiDAR to find trees in. In the stage file: `[planting]`.
- **The app in Korean** (Settings, Language; #234): every step, Settings, About and the dialogs; the language
  changes at once. English stays the default and the reference. The co-driver's calls
  stay in English, as the game's co-driver speaks them, and so does the log, which goes into issues as it is. The text
  is in `gui/web/locales/<lang>/`, a file per part of the app ([i18next](https://www.i18next.com), vendored), so
  other languages can be added, a part at a time ([CONTRIBUTING.md](CONTRIBUTING.md#translating-the-app)).
- **Course marking** (3 · Props, Course marking): arrows for the junctions (left, right, straight on; orange or yellow),
  distance boards (50 to 200 m, on a stake in the ground or a rubber foot on a road), jump measures (5 to 60 m) and
  corner cut poles, the game's own. Course marking's By rules places the arrows and the boards as the game's stages
  have them, at each junction an orange arrow the way the stage goes and a yellow one 100 m before, and boards 150,
  100 and 50 m before a sharp bend after a straight; no stage gets them without it. Jump measures and corner cut
  poles are by hand. Which way and which number are buttons on each one's card, and show on the map. The car knocks
  them over.
- **Parked vehicles** (3 · Props, Vehicles): parked cars (hatchback, saloon, estate, MPV, SUV, motorhome), crew vans and a
  recovery tractor, the game's own, put anywhere by hand. Each gets a model and a colour by chance, both changed on its
  card. Solid, as in the game's stages. In the stage file: `parked_car`, `crew_van`, `recovery_tractor` with `model`
  and `color`.
- **The ambulance's livery** (3 · Props): the stage's country's where the game has it, as until now (France, Monte
  Carlo, Greece, Spain, Wales, Finland, Sweden, Japan), elsewhere the nearest in looks; its card has the eight to
  choose another from. In the stage file: `model` on an `ambulance`.
- **Fences and crowd barriers further from the road** (3 · Props, Side props): clicking one opens a card on the
  map's right with its distance from the road's edge, 0.5 to 10 m (until now always 1.5 m a crowd barrier, 1.8 m a
  fence), for it alone or for all of its kind; the next one put on the map has it too. In the stage file: `offset_m` on its run.
- **The tape's colour** (3 · Props): clicking a tape opens its card, with red and white, red or green, the game's own
  three; One more draws another of the same colour. In the stage file: `color` on a `tape`.
- **Crowd barriers drawn anywhere** (3 · Props, Free props, Rally lines): click the line's points, as for the tape,
  on the road too; drag a point to move it, a faint one to bend the line. The build stands the game's metal barriers
  end to end along it, solid. In the stage file: `crowd_barrier` with a `line`, in `[rally] objects`. The one that
  follows the road stays, in Side props.
- **The route's points can be dragged**: while a stage is drawn, and on one there already with the new P tool in
  Route. Drag a point and only the stretch between the point before and the one after is made again, along the roads
  (straight with F); grab the line between two points and drag, and a new point is put in there; right-click takes one
  out. The rest of the line stays as it was, refined or not, and so does a detour beside the point moved: the line
  does not take a shorter way that it did not take before, unless the point between is taken out. A stage not drawn since the app started gets a point every
  500 m. While drawing, Ctrl+Z takes back the last change. L still reshapes the line itself.

### Changed

- **The legend is in the bottom right corner**, on the map and in the 3D view, away from the tools on the left. While
  driving in 3D it stays at the left: the minimap has that corner.
- **The LiDAR point cloud downloads faster in France**: each request waited for the answer to the one before, about
  5 s each and 15 s or more when IGN's server did not answer at all. Up to 6 now wait for their answers at once; they still
  start at least 1.1 s apart, as the server allows one a second, and all stop for a while when it says they are too many.
- **Rally items are placed only when you ask** (3 · Props): a stage got signs, tape and up to 150 spectators at its
  first build without being asked, as if they came with the trees and buildings. Now nothing is placed until By rules
  is pressed, for one kind or with the new Place all by rules (in place of Back to the rules), or one is put on the
  map by hand. A stage whose rally items were changed before keeps them; one that had them from the rules at each
  build loses them at its next build: press Place all by rules to have them again.
- **Fetch finds the trees and buildings** where they are ticked in Terrain, so they are on the map before the first
  build; ticked after a Fetch, the Fetch button turns orange once saved (about a minute more for a 7 km stage, longer
  where the LiDAR is still to download). By rules waits for them, as it keeps spectators out of woods and buildings; the
  build warns of spectators that stand in a building all the same.
- **Rally items in their shape in the 3D view**, low-poly, where each was a box: the vehicles by model and colour, the
  ambulance in its country's livery, the signs with their pictures, the tape red and white, red or green, the
  spectators as simple as an i. A stage built before shows them too, without building it again.
- **▾ on the map's props buttons shows its category** (3 · Props): with the mouse over it, the category's name and the
  kinds in it, where it showed the picture of the kind on the button.
- **Face the stage** is what the button on a rally item's card (3 · Props) says, in place of Face the cars; it turns
  the item as before.
- **The map's tooltips stand clear of the mouse**: about 28 px beside it, where they covered the item pointed at, and a
  rally item's follows the mouse as a line's does.
- **The buttons say what is running**: Fetch, Build and Update read "Fetching SS2…", "Updating SS2…" until it is done,
  Fetch all and Update all the stage they are at ("Updating SS2 (1/4)…"), and in 7 · Install the stage's own button
  "Installing…", "Updating…" or "Removing…".
- **A rally item's card on the map's right** (3 · Props): clicking one opens its card under + / −, the same place
  for each, no longer over the item and its turning handle; × or Esc closes it. Q and E turn the one picked 5° left
  and right, with Shift 1° (held, it keeps turning; one undo once the keys rest). One just put there
  is picked by a click on it, its tool then done.
- **The crowd barrier along the road is `crowd_barrier_line` in a stage file** (`[roadside] runs`), `crowd_barrier`
  until now. The old name is still read, and saved as the new one; an older version of the app does not read a file
  with the new name.
- **Rally items by what they are for** (3 · Props): the map's one Rally items tool is now a tool each for control
  signs, safety points, course marking, vehicles and spectators, beside Chicane and Rally lines, their names in the
  language chosen. Each has a colour: under its button, and on the map. The map's Props tools are under two captions:
  Side props, which follow the road (Road lines, the crowd barrier with them now), and Free props, put anywhere. There an item is a
  dot of that colour far away, a round badge of that colour with its picture nearer (its nose where it looks), and
  seen from above at its size once that is bigger than the badge, the vehicles in their shape (bonnet, windscreen, the
  ambulance's cross and lights).
- **The map's legend has the same boxes in Terrain, Props, Pacenotes and Build**
  ([#280](https://github.com/icq4ever/ACRMapGenerator/issues/280)): side roads, trees and buildings, surfaces, road
  edges drawn, along the road (guardrails and the other props) and rally items, in that order, each shown where there
  is something to show; before, each step had its own few. A box is one setting for all the steps: what is off in one
  is off in the others. Build keeps its own rows (the road, its views'), the boxes go under them; the 3D view's
  toggles are the same settings, in the map's words and counts, with the rally items now a toggle of their own; Terrain's
  and Props' Stage IR view has its own rows with the boxes under them, as Build's. Each box is on until turned off:
  the trees and buildings, off on the map until now, show at first.
- **"Find a place" is in Route only** ([#279](https://github.com/icq4ever/ACRMapGenerator/issues/279)): the search
  box and Ctrl+F are for finding where a route goes; in Terrain and Props the box sat over the 3D view's layer toggles.
- **The map's aerial photos are kept on disk** ([#260](https://github.com/icq4ever/ACRMapGenerator/issues/260)):
  a national aerial tile (IGN, PNOA, ...) is fetched once by the app and shown from the disk after that, so
  moving around the same place asks the server nothing, and a tile the server is too busy to send is still shown
  when it was seen before. The tiles are in the app data folder's `tiles/`, fetched again after 90 days; 2 GB at
  most, the oldest go first.

### Fixed

- **The 3D view shows the new build**: a stage opened in 3D before a build kept showing the one before it, without the
  rally items and trees just built, until another stage was opened or the app restarted. It also says when the stage was
  changed since the build it shows: rally items, trees and roadside come into 3D with a build.
- **Cancel stops a LiDAR download at once**: it was looked at between steps only, so a Fetch or a build went on until the
  step had all its point cloud, for minutes. What was downloaded is kept for the next time.
- **Spectators take their tape along when removed** (3 · Props): Clear, or removing the last one behind it, left the
  tape in front of them on the map. A tape that closes a side road or a bend stays.
- **Spectators no longer stand in the woods**: a small clearing was enough, deep among the trees and with no view of
  the road. A group's place now has at most one tree within 10 m, and none between it and the road. Where a stage has
  few such places there are fewer spectators than asked for. Press By rules (3 · Props, Spectators) for a stage placed
  before.
- **The app's text no longer goes missing after a quick restart**: opened while the one before was still closing, the
  app could show names like `map.box.side` in place of its text, and the language could not be changed. It now waits
  for the other to end, and asks for its text again when it does not come.
- **Install replaces a damaged Oodle library** ([#292](https://github.com/icq4ever/ACRMapGenerator/issues/292)): the
  builder's tools download it once and never looked at it again, so a damaged one could stop every install with
  `Fatal error. 0xC000001D`. It is now checked at each run and downloaded again when it is not right; a copy of your own
  (offline) still works, with a warning. After that crash the log says what to do.
- **A browser notice no longer shows as an error**: "ResizeObserver loop completed with undelivered notifications" in the
  status bar and the log, for example with the height graph open ([#259](https://github.com/icq4ever/ACRMapGenerator/issues/259)).
  Nothing was wrong; real errors still show.
- **The 3D view turns and zooms around what is under the cursor**
  ([#276](https://github.com/icq4ever/ACRMapGenerator/issues/276)): a left drag turned the view around the orbit centre
  (on opening, the middle of the whole stage, often far off screen or in the air), and the wheel zoomed toward it, so
  what you wanted to look at swung out of view. A drag now turns around the ground (or tree, building) under the cursor
  where it starts, and the wheel zooms toward the ground under the cursor, a share of the way to it each step; that
  spot stays under the cursor, and a drag past the limits (just below the horizon, straight down) stops there. Off the
  ground (the sky) both work as before. In Route, Terrain, Props,
  Pacenotes and Build; not while driving.
- **The 3D view plays the stage in Drive only** ([#277](https://github.com/icq4ever/ACRMapGenerator/issues/277)):
  looking around (Orbit) showed the car and the playback bar (play, the position slider, speed, countdown, voice) in
  every step, and the slider moved the view away from where you were looking. Orbit is now moved with the mouse only,
  with no car; Drive has the bar.
- **Signs with no level ground beside them stand just off the road**
  ([#271](https://github.com/icq4ever/ACRMapGenerator/issues/271)): a control, radio or medical sign with a ditch or a
  slope beside the road stood on the asphalt, at its edge, which narrowed a narrow road; now it stands just beyond the
  edge (behind a guardrail there is), and on the asphalt only on a bridge or by a wall. Place the rally day again
  (3 · Props, Rally day) for a stage placed before.
- **The 3D view's layer toggles and legend are no longer covered**
  ([#278](https://github.com/icq4ever/ACRMapGenerator/issues/278)): road edges, roadside, trees and buildings, and
  what the lines are (centre line, gates, start, splits, finish, steep), are one column at the bottom left, as the
  map's legend, above the Drive bar when it shows. At the top they went under "Find a place" and the view switch in
  Terrain and Props. The map's own legend is not shown over the 3D view.
- **Spectators no longer stand inside buildings**
  ([#275](https://github.com/icq4ever/ACRMapGenerator/issues/275)): the rally day's rules kept them clear of a
  building's middle only, so they could stand in a house anywhere off it (37 of 600 on La Fauge SS2). They now stay
  1 m clear of each building's walls as `[scenery]` draws it; the ambulance, the intervention car and the signs
  beside the road keep out of buildings too, and a tape that would run through one (a side road's, at a house on its
  corner) stops at its wall. The rally day is kept in the stage file as placed: place it again in 3 · Props, Rally
  day, then build.
- **A short stretch of another surface is drawn as road, not as grass**
  ([#272](https://github.com/icq4ever/ACRMapGenerator/issues/272)): on a stage mostly of one surface, a stretch of
  another under 5 % of its length (340 m of gravel on a 7 km tarmac stage) was drawn in the game as the ground beside
  it, grass in the middle of the road; the car still drove on gravel there. Install the stage again.
- **The map's aerial photos no longer stay grey for half a minute**: IGN's server sometimes never answers one
  request (about 1 in 20, however few are asked at once), while the same tile asked again comes at once. The
  app now asks again when a tile has not come in 4 s (3 tries), instead of waiting 30 s; zooming in and moving
  around a stage went from about 30 s a view to under 10 s.
- **Fetch no longer waits 2 minutes on an IGN request that gets no answer**: the same server silence hits the
  build's downloads (terrain, canopy and aerial imagery by WMS, the point cloud's COPC ranges; up to 1 in 7 in a
  test). Such a request was dropped after 120 s and asked again, or the build failed with "Read timed out"; it is
  now asked again at once after 20 s (WMS) or 15 s (point cloud) with no answer, twice; the last two tries wait
  60 s and 120 s, for a busy server that is slow to make an image. A dropped connection or a busy server (429)
  still waits a moment first.
- **"Downloaded data moved into _cache/" is said once** ([#266](https://github.com/icq4ever/ACRMapGenerator/issues/266)):
  opening a project made before 0.8.0 says its `_lidar/` or `_draw/` moved; it came up again after each edit or
  save until the project was opened again.
- **Marshals at the stop stand on the road** (#233): the group put at the stop zone stood beside the road, Hafren's
  open place carried over; now it stands on the road, the one who stops the car at the middle of it, as the start's
  stands at its line, and the rest spread across it. The marshals go in at the install: a stage installed with them
  keeps the old place until it is installed again.

## [0.8.0] - 2026-12-14

0.7.3 was never released: what it named is here.

### Added

- **Each stage's credits in a file, CREDITS.md**: the stage and its location, who made it (name, the email only
  when one is given, website), the tool, the licence of the stage's design and the open data it was built from
  (attribution, licence and link of each), then what to keep when sharing it. Build writes it into the Stage IR;
  Install writes it beside the stage's files in the game's `~mods` (`zz_acrmg_s_<id>_P.CREDITS.md`), so it goes
  along when the files are shared, and 7 · Install opens it (Credits) or shows it in its folder. The terms of use
  ask to keep it with a distributed stage ([docs/licensing.md](docs/licensing.md#creditsmd-the-credits-that-go-with-a-stage)).
- **The licence of a stage's design** (Location panel, Licence of the design; `[project] licence` in the project
  file): CC BY-SA 4.0, CC BY 4.0, CC0 1.0 or none. A new project starts with CC BY-SA 4.0, as the examples are.
- **Terms of use for the official builds** ([TERMS.md](TERMS.md)): the installer is free to use, and asks you to
  accept that a stage distributed in any form keeps the credit "Made with ACR Map Generator" and names the tool
  with a link where it is published; free distribution needs nothing more, selling needs permission first;
  following the data's, the software's and the game's licences is the user's responsibility. Until now the credit
  was a request.
- **A new version is told** as the app starts: when a newer release is out, the bar shows "v0.x.y is out", and a
  click opens what is new in every release since yours (their release notes), with a button to the release page.
  The app asks GitHub for the list of releases (no drafts, no pre-releases); nothing is downloaded or installed, and
  nothing about you or your projects is sent. Settings, Updates turns it off.
- **Rally items** (3 · Props): the start, flying finish and STOP signs with their warnings, radio and medical
  points, red and white tape on its poles, no-public signs, barriers, the ambulance and spectators, placed by rules
  taken from the FIA and RFEDA safety guides as far as the game has the pieces: side roads closed with tape and
  barriers, the outside of tight bends taped off, the public only 25 m from the road, 10 m when 1 m above it or 3 m
  when 2 m above, never below it, outside a bend or after a crest. All of it can be moved, turned, added, removed,
  cleared or placed by the rules again, group by group, with undo. The signs stand level with the road, or on its
  edge where a ditch or a slope leaves no such ground; everything rests on the ground as built; and the car knocks
  signs, cones, barriers and the tape's poles over and breaks the tape, as in the game's own stages. Spectators
  have a limit (150, up to 600 in the app; 0: none) and Shuffle puts them elsewhere. New stages and those built
  before have it at the next build; "Signs, tape and spectators" switches it off
  ([`[rally]`](docs/stage-format.md#rally-optional-on-by-default)).
- **Rally items on the Pacenotes map** (4 · Pacenotes, legend, rally items): the signs, tape, barriers, vehicles,
  marshals and spectators placed in Props show along the stage, as in Props but only to look at (their name on
  hover; they are changed in Props). Their own switch in the legend, on unless turned off; the guardrails' switch is
  now "along the road" (was "props"), as Props calls them.
- **Marshals at the start and the stop** (3 · Props, Rally items; a prototype, off unless ticked): the game's own
  marshals, Hafren South's, at the start and at the stop zone of the stage, moved to its road by the builder (#226):
  the one who calls the car to the line, the one who stops it after the finish, and those around them. Kept in the
  stage file (`[rally] marshals`) and put in at the install, so ticking it needs installing again (7 · Install says
  so), not building.
- **Chicanes by hand** (3 · Props, Chicane): round bales with chevrons to the left or to the right, chevron signs
  and cones, and hay bales, at any point of the map, on the road too; a click on one turns it or changes its
  arrows. The bales are solid.
- **The corners left on the line** (1 · Route, L): a point where the line turns more than a refined curve does
  for its spacing (as a line drawn or imported does) is filled light red; where the line is a curve already, or
  straight, the point is white. Rounding one (a double-click, or a drag) turns it and the points beside it white,
  and the line is judged as it is saved, so a project opened again shows what is still to round (Perafort SS8 as
  imported: 815 of 1,267 points; Vissi SS1, refined: 1 of 624). The mouse over a point says at once what it does:
  a double-click rounds the line there, drag moves it, right-click deletes it. Before, the double-click was only in
  the status line and the browser's slow tooltip (#219).

### Changed

- **A click in the Pacenotes list goes to the call** (4 · Pacenotes): the map moves to it and the list marks it; the
  call's panel opens with a double click, or a click on the call on the map, as before.
- **Spell out the calls is in the Pacenotes panel** (4 · Pacenotes), under the stage's counts, no longer at the foot
  of the map's legend.
- **Pacenotes have no named versions any more** (4 · Pacenotes): one set of pacenotes per stage, the one Build uses
  (`<stage>.pacenotes.json`); Save (Ctrl+S) writes the changes into it and Ctrl+Z undoes them. The Versions row
  (Load, Keep…, Back) is gone: the version a stage's pacenotes came from could hold older ones than those in use,
  and loading it replaced them. Versions an earlier app kept (`<stage>.pacenotes.<name>.json`) stay on disk but are
  not read, and Export this project leaves them out; to use one, copy its content into `<stage>.pacenotes.json`.
- **The example is a zip** (`examples/la_fauge.zip`, as Export this project makes it): unzip it into the projects
  folder and open `la_fauge.acrmg`, so its builds land there and not in the app's folder. La Fauge is brought up to
  date: four stages, each with its pacenotes (SS1 a test of the extremes, SS2 worked on in detail, SS3 and SS4 not
  yet). The `examples/la_fauge/` folder and the Corsica example are gone; the tests keep the earlier La Fauge as
  `tests/fixtures/la_fauge/`.
- **Export this project always keeps who made it** (#239): the project file's author and the stages' author keys go
  in the zip as they are; the question whether to leave them out is gone, so a design shared keeps its original
  authors.
- **One folder for a project's caches** (#231): the point cloud (`_lidar/`) and the roads for drawing (`_draw/`)
  now go in `_cache/lidar/` and `_cache/draw/`, so the project folder says what can be deleted and made again. A
  project from before moves them as it opens, and the app says so once: a rename (instant, even for many GB), with
  its download records, so nothing is downloaded again. Not undone: an older app opening the project afterwards finds neither and
  downloads again ([projects.md](docs/projects.md#layout)).
- **Beside tarmac every ditch keeps its outer lip at 10 cm.** A tarmac road's ditch is dug to one shape, so its outer
  side no longer climbs the cut, however high: the lip, 1.5 m out, is held 10 cm above the road and the ground behind
  graded 1:1.5 up to the terrain, steeper only where that would not meet it within 4 m. On Perafort's seven stages the
  length of ditch with a lip above 12 cm goes from 36-67 % to 4-10 %, most of what is left the 6 m at a ditch's ends. Beside
  gravel and snow nothing changes (only the low banks' lips are held), and a mixed stage changes over where its surface
  does. In front of a wall the mesh's outer row no longer jumps up to the ground behind at some points. The stage needs
  building again. By @aleixpg (#224).
- **The app says when it waits for the OSM roads, and the edits go on meanwhile.** Selecting a stage downloads its
  OSM roads from Overpass when they are not there yet, which can take minutes when the servers are busy. A band over
  the map now says so (which stage, for how long, the server's last word) and goes when they are here. The download
  no longer holds the app's other work: a point dragged or double-clicked while it runs was not drawn until the
  download ended, as if the editor did nothing (#220).

### Fixed

- **A slow IGN server no longer stops a build.** When the Géoplateforme (data.geopf.fr) took more than 120 s to
  answer one tile of the French terrain, canopy or BD ORTHO, or one block of the LiDAR HD point cloud, that step
  failed at once (`ReadTimeout`). A timeout or a dropped connection is now tried again, up to four times with a
  longer wait each time, as a server error already was.
- **A stage's name changed in the app reaches the game's menu**: the place (the menu name, e.g. "Le Teil") went into
  the route file but not into the stage file's `[stage] name` and `title`, which the build puts in the menu, so the
  menu kept the old name. Save now writes it into both, and puts right a stage file an earlier app left behind.
- **Tarmac no longer runs over the ditches and up the banks.** Road found in the LiDAR was anything as bright as the
  tarmac within 7 m of the line, and dry soil and rock often are. Now it must also be level with the road: ground
  steeper than 20 degrees, or well above or below the road there, is none. A lined ditch keeps its lining all the way,
  and nothing behind it is road, except at a side road's mouth. Perafort PR87 SS8: 30 % of its 13.4 km of ditch was
  drawn and driven as tarmac, now none; tarmac beyond the road's edge on steep or uneven ground 23,800 -> 2,100 m².
  The stages need building and installing again. By @aleixpg (#216).
- Scenery: the step no longer runs out of memory on a long stage with far trees the first time it reads the LiDAR
  (Perafort SS8: "MemoryError: Unable to allocate 156. MiB"). A LiDAR file read whole keeps only the fields used, 14
  bytes a point instead of the file's 42, and only the points near the road get coordinates (ICGC and Estonian point
  clouds): Perafort SS8's scenery step 2.8 GB at most instead of 5.9 GB and 165 s instead of 219 s, with the same
  trees, buildings and ground cover. A build that finds the points kept is as before. By @aleixpg (#210).
- **A stage deleted from its project while installed no longer blocks 7 · Install.** It stayed in the game, every
  install and uninstall stopped on its missing Stage IR and said to uninstall it, and nothing in the app could: it had
  no row any more. The Install page now lists such stages, with a button that takes them out of the game. Its list
  of what the builder needs also takes half the time (0.55 -> 0.30 s: it looked for the running game twice). By
  @aleixpg (#225).
- **Aerial tiles of a country's own imagery no longer stay grey** (IGN in France, PNOA in Spain, and the others
  cut to their border): a tile the server failed once (busy a moment) was never asked for again, so blocks of the map
  stayed grey until it moved. They are now asked for again 1, 2 and 3 s later, as the other tiles were.
- **No more stretched textures on the ground, the walls and the road.** The game's mesh holds texture positions with
  few digits, so the further from the stage's origin (the ground, the walls) or from its start (the road), the more
  they were drawn as long streaks. They are now kept small (`builder/`, `UvWrap.cs`). Installed stages need
  installing again. By @aleixpg.
- **The hills behind no longer float.** A ring without ground up to 130 m wide was left between the ground by the road
  and the distant terrain; the distant terrain now reaches under the ground's edge (`builder/`,
  `Visuals.VistaCover.cs`). Perafort PR87 SS8: 13,800 triangles more (+0.4 %). Installed stages need installing again.
  By @aleixpg (#218).

## [0.7.2] - 2026-12-13

### Added

- **Export this project** (Settings, This project): the project as saved in one zip to send to someone, without
  what Fetch and Build get again (`_lidar/`, `_draw/`, `.manifest.json`, each stage's `build/` and `stage_ir/`),
  pacenote drafts not saved or backups: a project of 2 GB is a zip of a few hundred kB. When the project names who
  made it, the name, email and website can be left out of the zip; the project keeps them. Unzipped into the projects
  folder, it opens as it was (docs/projects.md).
- **Three splits or more** (1 · Route, `[timing] splits`): a stage may now have as many splits as you place, as
  the game's own stages have up to 5 (6 sectors); the build places a race sector at each and gives the menu each
  sector's length.
  More than 5 builds too, with a warning, as more has not been checked in the game yet. One split is still ignored,
  and none still gives two at 1/3 and 2/3. A stage of two splits builds exactly as before (#209).
- **The props on the Pacenotes map** (4 · Pacenotes): a box in the map's legend shows the guardrails, parapets,
  fences and crowd barriers placed in Props (3) beside the calls, to see them while calling the road (`props: N`;
  kept on or off); the mouse over one names it, its side and where it runs. They are only shown here: Props changes them.
- **A call's words before and after its corner** (4 · Pacenotes): the call's box is now laid out as it is said:
  the words before the corner | the corner (grade, side, ±, its shape) | the words after it. A word clicked in the
  list goes to the side the game mostly says it on (caution, brake before; the others after), or to the side
  clicked to take them (click it again to stop); drag it to put it on the other side or in another place, click it
  to send it across, × removes it. The box is in the app's colours now, not Leaflet's white. A brake after a corner is an early
  call for the next one, as the game's own stages do: "right 4, brake, into left 3". Edits keep the two sides
  (`pre`, `extras`); edits saved before read as they were said (from #202).
- **The weather of the place's region**: the stages no longer all get Wales' weather (rain almost half the time,
  clear skies hardly ever). The Location panel (1 · Route) picks one of the game's regions for every stage of the
  location (Wales, Greece, Alsace, Monte Carlo, Sweden, Livigno), each shown with how often it is clear, cloudy,
  rainy, foggy or snowy and how warm a clear midday is, as the game's tables have them. Auto, the default, goes by
  the climate, as the scenery's palette does: Greece by the Mediterranean, Alsace in temperate Europe (Wales in
  Britain and Ireland), Sweden up north. The choice is kept in the project file (`[location] weather`); Install
  shows each stage's in a Weather column, its figures on hover, and marks installed stages out of date when it
  changes. The builder copies the region's weather from one of its vanilla stages (`builder/` `Weather.cs`).
  By @aleixpg (#153).
- **Four times the trees on a long stage.** When the builder places the game's meshes by reference, the trees more
  than 30 m from the road have a cap of their own (100,000): the game draws them as its low-poly impostors from about
  35-55 m, so they cost little. The near ones keep their 30,000, and so do the trunks the car can hit. Perafort SS7:
  117,842 trees instead of 29,919; SS6: every tree found (42,822) instead of the nearest 29,937. By @aleixpg (#162).
- **Ground look: what the slopes and the patches do, drawn.** Under Rock from, a 0-90° bar shows which slopes are
  drawn as grass, banks and steep faces; it follows Dirt from and Rock from while they are dragged. The ⓘ beside it
  opens a cut through a hillside, each piece coloured by its slope at its true angle, and 200 m of ground with two
  grasses mixed by Patch size and the seed: the pattern the build places for that seed (the builder's noise, checked
  against its C# by a test).
- **Ground look: relief.** Each of the game's ground textures now comes with its own normal map and roughness, as on
  the game's own stages, so grass, stones and rock catch the light instead of looking painted flat.
- **The grass fades out 100-150 m from the camera**, as the game's own small ground cover does (the builder's
  `[objects] cover_cull_m`), so only the clumps near the car are drawn. Trees, grass and objects on the service
  park's pad are left out, and those where the pad blends into the land follow the levelled ground.
- **Denser grass along the road.** When the builder places the game's meshes by reference, up to 200,000 grass
  clumps (was 30,000): a long stage now keeps every clump its grass density gives (Perafort SS4: 137,000 instead of
  the nearest 30,000). They fade out as above, so only the clumps near the car are drawn.
- **Grass on the open ground under the trees.** Short grass is mostly classed as bare ground in the LiDAR, so open
  ground was grass only in the 4 m beside the road. Where the land cover map says forest, orchard, olive grove,
  vineyard, scrub, grassland or a green zone, open ground is now grass out to the whole ground cover band (`cover_band_m`),
  under the trees' crowns too (the forest floor, which the LiDAR does not see); fields, towns and roads keep the 4 m
  verge, side roads stay clear (Perafort SS1: 31,600 clumps instead of 5,000; in its pine wood 0.4 a square metre
  instead of 0.02).
  For now only with the Catalan land cover (ICGC); elsewhere as before.
- **Low plants among the grass.** On open ground, low herbs, flowers, sorrel, short dry grass and creeping broom
  now grow beside the grass clumps; under the trees, dead leaves, plant debris and twigs. All are the game's own
  plants, under half a metre, picked to suit the stage's palette. `grass_density` sets how many (a quarter of the
  grass samples at normal). The flat ones lie on the ground's slope. They fade out at the same distance as the grass
  (Perafort SS1: 17,600 low plants beside its 31,600 clumps).
- **No trees against houses.** A tree whose crown (its mesh's plan box, as placed) comes within 1 m of a building is
  left out, as it went through the game's house drawn there.
- **Trees out to the horizon** (`[scenery] far_trees_m`, 100 m by default, 100-240 m on Terrain's **Far trees out
  to** slider, 0: none). Past `max_distance_m`, the LiDAR's trees are found on a coarser grid (1 m) out to there and
  placed as the game's own trees, without a trunk collider. Before, the trees stopped at 60 m and the land beyond
  looked bare. They stay within the ground the game draws in detail (250 m from the centre line) and only go in when
  the builder places meshes by reference. Perafort SS1 at 240 m: 5,200 more trees, about 100 per 100 m of road at
  100-200 m out (Loutraki 87, Bollène 65). The first build downloads the LiDAR files that reach that far; the scenery
  step reads the point cloud as far, so 240 m takes several times as long as the near trees alone.
- **The grass laid out as the game's own stages lay theirs out** (measured on five of them):
  - **Sizes.** Each plant has the game's size range, so much of the grass is now 2–6 times bigger and covers far
    more ground.
  - **Edge band.** A denser band of short, flattened grass and litter runs along the first 2.5 m beside the asphalt,
    with twice the samples of the ground beyond.
  - **Zones.** Clumps and debris grow near the road and the taller grasses beyond.
  - **Far grass.** Past the cover band, one big, sparse grass goes out to `max_distance_m`.
  - **Too close to the road.** A plant there is made smaller to fit rather than left out.
  - **No black grass.** Four of the game's grasses (`GrassClump_01`, `FieldGrass_01`, `WildGrass01`, `Ribwort_01`)
    take their colour from the ground of the game's own stage, which ours do not have, so they showed near black.
    They are no longer used; others of the same height take their place.
  - **Ditches and side roads.** Ground cover keeps out of the ditches and off the asphalt of side roads, junction
    corners and widenings.
  - **Perafort SS1:** almost 1 plant a m² from 1 m to 2.5 m beside the asphalt (half that before), and grass out to
    60 m instead of 25.

### Changed

- **Grass, soil and rock on banks in larger patches** instead of a patchwork of single triangles (game ground
  textures): each takes its texture by the slope smoothed over its neighbours. By @aleixpg (from #184).
- **Smoother ditches and banks.** Where the ground beside the road is steep or has a ditch, the mesh now has rows along
  the road out to 6 m beyond its edge instead of a square grid, and the terrain there is averaged along the road
  (`export/banks.py`), so a cutting's face no longer zigzags in jagged triangles. Creases over 30 degrees across steep
  ground 1.5-6 m beyond the edge, SS7: 12.0 km -> 2.1 km. 4-7 % more triangles, and the mesh is made a little faster.
  The trees, fences and grass stand on the same ground. Merged before it was seen in the game (#197's label, "needs
  review"). By @aleixpg (from #184).
- **No more white posts along the road's edges.** The posts every 50 m on both edges were a check of the road's width
  from the first tests, not real roadside posts, but read as such. They are now off; Install (7) has a box, "Edge
  posts (check the road's width)", to draw them again, kept in the project file (`[install] edge_posts`).
  Installed stages show as out of date until installed again.
- **A stage built again with the same result no longer needs installing again.** Install now compares what the
  stage's Stage IR holds with what its installed copy was built from, not their dates, so building again after an
  update that changes nothing for that stage leaves it installed (a few minutes a stage saved). A stage installed
  before this still goes by the dates until it is installed once more. By @aleixpg (#164).
- **Installing is about a minute faster**: the game's menu tables are made and checked in 12 s instead of 89 s
  (eight stages), reading each stage's file without its trees and other objects, which the menu does not use.
  By @aleixpg (#163).
- **A long stage's Stage IR terrain is lighter from 60 to 200 m off the road**: when its terrain would exceed 3 M
  triangles (the builder's budget), it is built again 8 m apart there instead of 4 m (about 9,000 triangles a km
  instead of 34,000), and the log says so. Other stages keep the 4 m ground. With the road no longer built past the
  stop, Perafort SS7: 6.19 M collision triangles -> 3.79 M. By @aleixpg (from #161).
- **Building the Stage IR again is faster**: the ground's colour tiles are kept encoded between builds and encoded
  again only when their image changes (Perafort SS4's ground bake: 48 s the first time, about a second after).
  By @aleixpg (from #159).
- **Building a stage again reads the LiDAR far faster** (whole-file point clouds: Catalonia, Estonia). The points
  near the road are kept between builds in the project's `_lidar/near/`, so building again after a change reads
  them from there instead of the whole point cloud files (Perafort SS4's scenery step: 200 s the first time, then
  about 80 s; 2.4 GB kept for that stage). Fetch now also downloads the files the trees and buildings will be read
  from, so a build downloads nothing. By @aleixpg (from #159).
- Building the Stage IR's terrain looks the fine terrain tiles and the road surface up faster (the tiles none of the
  points are on skipped, the surface labels in one array), with the same result. By @aleixpg (from #184).
- The scenery step sorts the point cloud into tiles and cells about twice as fast (Perafort SS5, 70 million points: 21 s
  to 9 s of the step), with the same result. By @aleixpg (#183).
- **Terrain, Trees and buildings: "Max. distance from the road" is now "Near trees and buildings out to"**, beside
  "Far trees out to". Since the far trees, it says where the trees are solid (the car hits their trunks, kept clear
  of the road) and where buildings go, not how far the trees go. The settings' hints say so, and
  `docs/stage-format.md` has a table of the near and far trees and the caps on how many.
- Side roads drawn in the route file find the side road they branch off much faster: each end is measured only
  against the side roads near it (Perafort, 1,212 drawn side roads: 24 s -> 0.4 s; the same side roads as before).
  By @aleixpg (#160).
- The fine terrain corridor says when the terrain provider's own model is coarser than its 0.5 m grid (Copernicus
  DEM 30 m, Wales and Estonia 1 m): its log warns that the corridor interpolates that model and adds no detail.
  Each terrain provider now states its model's cell size (`SourceInfo.res`). What is fetched does not change.
- Scenery: where the stage's country has no palette of its own yet, the Terrain step's palette menu says that "Auto"
  draws it with Mediterranean as a guess ("Auto (Mediterranean: no palette for this country yet)"); it fell back to
  Mediterranean without a word before. The fallback is one constant (`export.scenery.DEFAULT_PALETTE`) and one
  function (`auto_palette`), used by the export and the app alike.
- Exporting a stage with ground cover is faster: the grass, bushes and stones are placed and set on the ground all at
  once instead of one by one (Perafort SS4: 195 s before, 121 s now with four and a half times the grass). Which mesh,
  turn and size each clump gets is drawn anew, so a rebuilt stage's grass is not where it was. The trees are cleared
  of the road and set on the ground all at once as well, and the scenery step sorts the point cloud into tiles and
  writes its samples without a Python loop per point (Perafort SS1: the scenery step 55 s to 42 s, the export's trees
  and ground cover 6.3 s to 2.9 s, the same trees and grass).
- The road look menu (Terrain) says what each asphalt looks like, not only its name. Lightest to darkest: Alsace,
  Greece (Elatia: weathered, with patches of soil and gravel), Monte Carlo, Alsace dark. Auto names the one it uses
  (Monte Carlo for tarmac).
- **A ditch beside a low bank no longer climbs it.** The terrain model draws a field's edge or a gentle bank
  spilling towards the road, so a ditch's outer side rose up it (on La Fauge SS2, 4.6 km of its 10.8 km of ditches).
  Where the ground 1.5 m beyond the edge is up to 1 m above the road, the ditch's outer lip there is now held 10 cm
  above the road and the ground behind graded 1:1.5 up to the terrain, within 4 m; the hold fades out by 1.5 m, so a
  cut into a hill keeps its ditch as before. In front of a wall or rockface the lip is held at any height (the wall or
  boulders reach down to it). The trees, grass, fences and barriers beside it stand on that ground, as the mesh draws
  it (`HeldGround` in export/terrain_mesh.py). SS2: verge and terrain triangles steeper than 45° 12,487 → 7,571. The
  stage needs building again.
- Internal: the distance along a line and the reading of a layer's line are one function each
  (`core.curve.arc_length`, `core.files.read_line`/`read_feature`) instead of copies in 20 modules. The output is
  the same to the bit; after updating, each stage builds its steps again once, as the code they run changed.
- Internal: the line every so many metres and its left normals are one function each (`core.curve.resample`,
  `left_normals`) instead of copies in the terrain mesh, the held ground, the scenery, the roadside, the point
  cloud, the side roads and the centre line. One rule for the line's end: the last whole step, never past it. The
  scenery's distance to the road's edge took a point past the end before, with no direction, so things beyond the
  finish were measured from there: on La Fauge SS2 44 trees there are now 0.3 m less far along and up to 0.25 m
  farther from the edge, and 2 grass clumps 62 m past the end are left out. Nothing else changed (the terrain mesh
  to the bit).
- Internal: the Stage IR's objects (rotations, templates, colliders, the game's meshes, boxes) are built in one module,
  `export/ir_objects.py`, which the roadside and the scenery share; the scenery no longer reaches into the roadside's
  private functions. The Stage IR is the same to the bit.
- Internal: what the export asks of the ground is written down (`core.raster.Ground`: `sample`, `bounds`, `res`).
  The held ground and the layered terrain no longer hand on every other attribute of the raster under them
  (`__getattr__`), and the terrain mesh takes its extent from `bounds`. The Stage IR is the same to the bit.
- Internal: the Stage IR export (`export_stage_ir`, 510 lines) is cut into its steps: the road, the section, the
  gates and timing, the roadside and the held ground, the terrain mesh, the collision, the vista, the objects; what
  is left assembles `stage.json` (210 lines). `render/objects.glb` is written once, not once for the roadside and
  again with the scenery. The Stage IR is the same to the bit.
- Internal: the scenery step (`build_scenery`, 270 lines) and the centre line step (`extract_centreline`, 150) are
  cut into their steps the same way (the data check, the land cover, the near and far tiles, what is within reach;
  the LiDAR suggestion, the edges, the height profile). Their files are the same to the bit.
- Internal: the game's meshes the scenery and the roadside place (houses, stones, boulders, trees, ground cover) are
  named fields (`game_assets.GameMesh`, `TreeMesh`, `CoverMesh`) instead of tuples read by position. The Stage IR is
  the same to the bit.
- Internal: Install (`install.py`, 1,032 lines) is a package by what it does: `folders` (the game, the work folder,
  ~mods), `stage_spec` (a stage's ACR id, sky, road look, the spec's arguments), `needs` (what the builder needs),
  `status` (what is installed, out of date) and `jobs` (the install, uninstall, check and fix jobs). The install job
  and the build job share one background job (`job.Job`: state, step, cancel, snapshot). Nothing the app shows or
  the builder gets changed.
- Internal: the GUI's builds and views (`builds.py`, 1,511 lines) are a package the same way: `build_job`,
  `view_cache` (the images' cache and map overlays every view shares), `map_views`, `scene3d` and `pacenotes`.
  Every view of La Fauge SS2 is the same as before.
- Internal: the page's script (`gui/web/app.js`, 3,989 lines) is cut by its sections into 12 files loaded in turn
  (app, helpers, map_tools, view, project, fetch, stage, sideroads, marks, line, steps, wiring), the code as it was.
  A new test loads the page in a headless Chrome or Edge and fails on any script error, such as a file calling at
  load a function of a file loaded after it.
- Internal: the GUI's `api.py` keeps to what the page needs: the build states, the check of the route against the
  stage file and Save's steps are the Session's (`build_states`, `route_changed`, `save_all`), the work folder's
  change is `core.relocate.change_work_dir`; the four map overlays go through one `_tiles`, Build and Fetch start
  through one `_start_build`, and one check says what is running. A new test checks that every name the Api uses
  is one it has. The messages when something is running now say "a build or a fetch" throughout.
- Internal: the page keeps one cache of the built stage's views for Route and Build alike (a view seen in one is not
  asked for again in the other), one road-look menu for Route's surface placemarks and Terrain's stretches, and one
  legend row and legend helper in place of six and ten copies. The Terrain step's sliders take their ranges from
  Python (`core.stage.ADVANCED_RANGES`, next to the settings), and a test keeps each within what the stage file takes
  and around its default.
- Internal: a new stage file gets its working CRS (`[terrain] crs`, its country's) written as any other key,
  not by finding the template's `crs = "EPSG:2154"` line, which a change to that line would have broken silently
  (outside France the stage would then have worked in Lambert-93). A test writes a stage in another CRS.

- Internal: the scenery's temperate and boreal palettes and house styles are written once, where the game's own
  trees and houses of those regions are (`game_assets.MORE_PALETTES`, `MORE_HOUSE_STYLES`); the first versions
  beside the Mediterranean ones were overwritten at import, so tuning them did nothing. The tables in use are the
  same.

### Fixed

- **A corner's box in 3D and Drive is shown whole** (4 · Pacenotes): the box with the words before | the corner |
  after stood in the view's right corner and ran off its edge; it is now centred above the play bar, under the drive's
  call cards.
- **Trees on Estonian stages again.** Along Vissi SS1's road the point cloud has 3.7 points/m², under the 4 the
  scenery step asked for (set on France's far denser LiDAR), so no tree was placed. Each point cloud provider may now
  state its own least density; Estonia's is 3.0, at which Vissi SS1 gets 18,775 trees, 6.5-28 m tall, as its forest
  is. The stage needs building again (#207).
- **A call found by the app can be removed and moved again when a call added by hand is beside it** (4 ·
  Pacenotes). Its removal went to the added call instead, which silently went away, and the found call stayed: Remove
  did nothing and dragging it left a copy behind. A removal or change now only looks at the calls the app found
  (#203).
- **No scattered triangles of tarmac in the verge and the ditches.** The verge is tarmac only where a side road or a
  widening crosses it, not wherever the road found in the LiDAR frays a little over its edge. By @aleixpg (from #184).
- A stage whose line runs on past the stop no longer has all of it built: at most 150 m past the stop, as past the
  finish without one (Perafort SS7 meshed 11 km of road beyond it). By @aleixpg (from #161).
- A long stage's Stage IR no longer fails on the distant terrain's triangle cap (Perafort SS7, 34.8 km: 602,893 of
  600,000). Under the drawn corridor, where the builder leaves the distant terrain out, its grid is the coarsest
  (64 m): 516,471 triangles, the part seen unchanged. A stage longer still takes a coarser grid step by step, the
  fine band first, and says which. By @aleixpg (from #161).
- **No more gaps through the ground beside the road.** On long stages the verge, the ditches and the road's edge had
  gaps you could see through from the car, and torn painted lines: the triangulation moved its points at random to
  tell them apart and, in a big tile, left some out, so neighbouring triangles no longer met (Perafort SS7: 94,706
  edges not joined, 2,860 of them with a step of over 10 cm, up to 2.3 m; now none). Thin cracks along the 1 km tiles'
  edges near side roads are closed too (Perafort SS1: 144 edges, now none). The stages need building and installing
  again. By @aleixpg (from #184).
- Terrain: the Far trees slider is turned off where the stage's point cloud gives no trees, as the Trees box is;
  it stayed on there before.
- Stage IR: `respawn.median_gate_spacing_m` is the gates' median spacing, as its name says, instead of the 10 m they
  are laid at (the timing points come between). The same on the stages built here (SS2: 10.0).
- Scenery: where the point cloud can give neither trees nor buildings (too thin, or without those classes) and
  no ground cover is asked for, the step no longer reads the whole point cloud for nothing; it writes no
  trees, buildings or cover and says why.
- Install: an install record (`work/acr/install/state.json`) that cannot be read is listed under "What the builder
  needs" with its path and what to do (delete it, then install again). Before, every stage just showed as not
  installed, and the install script stopped on the file with PowerShell's JSON error.
- The fine terrain corridor and the canopy reuse a tile fetched before only when it is at the cell size and size
  asked for; a tile from before a change of either, or one cut short by a stopped fetch, is fetched again. They
  were taken by their file name alone. The tiles already fetched all pass (437 corridor and 235 canopy tiles
  checked here), so nothing is fetched again after updating.
- Point cloud: the road's intensity now takes the ground points of class 8 too (LAS 1.2's model key points, as the
  ICGC's Catalan point clouds class part of the ground), as the scenery already did; it took class 2 only. Both
  read one list (`core.laz.GROUND_CLASSES`). Only Catalan stages change: IGN's and Estonia's point clouds have no
  class 8 (checked on Vissi's tiles). The point cloud step runs again once.
- Roadside: two runs of one kind on one side that start in the same metre (overlapping, or both just before the
  line's start) no longer give their pieces the same instance id; the repeats get `-2`, `-3`, .... The builder keys
  the instances by id, and its stage-check stopped on a repeat. Stages without such runs are unchanged (none of
  the ten built here had one).
- The road's edges work again in 1 · Route: since the left-normals change above, selecting a stage said an error
  and W (editing the road's edges) did not open, as the edges asked for a function that had gone. A test now checks
  every import inside the package's functions.
- Placing the drawn side roads no longer fails when two of them not yet placed have the same name (Perafort
  SS7), and is faster: Perafort SS7, 119 lines, 393 ms to 30 ms, with the same result.
- Moving the far trees' slider out now makes the build read the point cloud that far again. Before, it kept the
  trees it had found out to the earlier distance, so the stage got no new far trees.
- Ground look's sliders (Dirt from, Rock from, Patch size) now reach as far as the stage file allows (10-89°,
  5-200 m). A value set by hand past the old ends (75°, 100 m) is no longer clipped and written back when touched.
- Deleting a project's point cloud (Settings) or moving the work folder now waits until a build or an install is
  done. Closing the window during an install now asks first, as during a build. The close prompt lists only the
  open project's unsaved pacenotes.
- Changing the road's look now builds the Stage IR again, which kept the earlier look until something else changed.
  And editing the code a step runs now builds that step again in more cases: several steps missed modules they use
  (the road's surfaces and look, the timing, the trees over the road, the side roads' paved rule, the centre line's
  edges, the façades, the menu pictures). A test now checks every step's list. After updating, each stage builds
  its steps again once.

## [0.7.1] - 2026-12-11

### Added

- **A Props step** (3, #122): what stands along the road, the guardrails and parapets, with their rows, map tools and
  advanced settings; Terrain keeps the ground (surfaces, painted lines, ground look, ditches, walls, rockfaces, trees
  and buildings). Both edit the same stage on the same map, each step's kinds drawn faintly in the other. The steps
  after it move on one: Pacenotes 4, Menu 5, Build 6, Install 7 (Ctrl+1 to Ctrl+7).
- **Fences and crowd barriers** (#125): placed by hand in Props (Road lines: wire and wooden fences; Rally lines:
  the crowd barrier, the first rally-day kind, under its own heading in the panel), built as the game's own pieces end
  to end on the ground beyond the verge: the Alsace wire fence (hexagonal netting on posts, 1.7 m), Livigno's wooden
  fence (two log rails, 1.2 m) and the service park's crowd barrier (1.1 m). No rule places them (no Place by
  terrain). Stage file: `kind = "wire_fence"` / `"wooden_fence"` / `"crowd_barrier"` runs.
- **Earth ditches**: a ditch can be dug in the soil, unlined (`finish = "earth"`), drawn in the game as bare soil and
  driving as the ground beside it (grass), where a concrete lining looks out of place in the country. The stage's
  lining (`[roadside] ditch_finish`) is set in Terrain's Advanced settings (Ditches: Lining); a ditch clicked on the
  map can have its own.
- **3D: what stands beside the road** (#125): guardrails, parapets, retaining walls, rockfaces, fences and crowd
  barriers where the Stage IR places them, as its preview shapes: the fences and barriers in simple round bars (a
  post and wire netting, two rough logs, a tube frame with rounded corners on splayed feet), each in its colour; the
  game draws its own meshes. A box beside the view (roadside) shows or hides them.
- **3D: trees and buildings** as simple shapes at their measured size: a conifer a cone, a broadleaf a round crown,
  each on a trunk; a building a box as the Stage IR places it (cut back from the road where it came too close, a
  game house at its own size). Only those the Stage IR places, so the view shows what the game gets; a box beside
  road edges shows or hides them.
- **Façades on blocks of flats** (`[scenery]` buildings): a building box of two storeys or more that no game house
  fits is drawn with windows and their roller shutters, balconies up whole columns and a ground floor of shops and
  doorways, storey by storey, in ochre, off-white or salmon plaster (one per building, every piece of a split one
  alike, picked by its place). Only where it looks like flats: in Catalonia where the land cover says a town (not
  farms nor industrial estates), elsewhere 6-25 m deep, up to 19 m high and not a tower; sheds and towers stay grey
  boxes. One procedural texture atlas (export/facades.py, no game pixels) adds about 1 MB to the installed stage.
  Needs the builder's fork extension (`acr_facade`).
- **Ground look** (`[native_ground]`, off by default; Terrain's Ground look): the ground in the game drawn with the
  game's own tiling textures instead of the aerial imagery stretched over it: grass, dirt on banks, rock on the
  steepest faces, gravel on the verge, each a choice of the game's textures, with their size, the slopes, the patches
  that mix a class's textures and their seed. Box-projected UVs, so nothing stretches on banks and cuttings. Only the
  look: heights and surfaces stay, the stage needs installing again, not building (Install says it is out of date).
  The builder's native ground (`builder/config/native-ground.toml`), `native_terrain_texturing.py`.

### Changed

- **Terrain's Roadside: what is on the map is what is built** (#122). A row per kind (ditches, walls, rockfaces,
  guardrails, parapets) with its icon (its picture on the mouse over) and how many are on the map and how long:
  **Place by terrain** places that kind by the rules, keeping clear of the other kinds on the map (a ditch leaves a
  guardrail's shoulder alone, a parapet a guardrail's place, a rockface a wall's); **Clear** the kind off; **Place
  all by terrain**. The kind tick boxes and *Use the rules* are gone, and so is the build placing ticked kinds that
  were not on the map. A stage file with kinds turned on and none placed (by hand, or before) still builds by the
  rules; the app says so and offers to place them. One by hand: the map's Roadside tools, as before.
- **Props' map tools by set** (#125): one button per set instead of one per kind, the guardrails and parapets now in
  **Road lines**. The button places the kind used last (its icon shows which); its ▾ opens the set's picker, the kinds
  with their pictures on the mouse over (a search and the recent ones once a set has many). Road objects and Rally
  day follow as their kinds come. A kind picked stays picked, in Terrain too: each two clicks add one more, Esc ends.
- **The pictures on the mouse over to scale**: every kind drawn at 1 m = 20 px with a person 1.75 m tall on the road
  beside it, so a 1.7 m fence and a 1.1 m barrier look their size.
- **A ditch's depth and lining in a popup**: a ditch clicked on the map (or in the Placed list) opens them there, in
  the panel's colours, not under the panel's rows.
- **Trees and buildings on the map from the legend**: the box that shows the last build's trees and buildings is in
  the map's legend (beside the side roads) in Terrain, Props and Pacenotes, kept between sessions, no longer at the
  foot of Terrain's panel.

### Fixed

- The elevation graph (G) after the 3D view in Route, Terrain and Props: the 3D view hid it and the map did not show
  it again until another step was opened, so G and its button did nothing. Also the map's keys: a box or list
  clicked in the 3D view kept the focus, hidden, and every key went to it.
- 3D: a flat grey triangle over a crest ahead, now and then while driving: the distant terrain (16 m, under the
  corridor too) showing where it passed above the corridor's terrain. Its triangles over the corridor are left out,
  as the builder does in the game; along the corridor's edge they stay, so the sky does not show through there.
- A building longer than 40 m (a factory shed, a warehouse) is placed as equal boxes side by side: one box of 141 m
  failed the builder's check of the largest object (80 m in plan), and the install with it.
- Road UVs stretched at junction mouths and in tight bends (past 1.5x) are laid world-planar at the same scale, as
  the side roads further out are: they could fail Install's road-UV check (95 % within 1.5x).

## [0.7.0] - 2026-12-10

### Added

- Terrain's map shows the stage's side roads too (read only: they are edited in Route), with a box in its legend to
  show or hide them.
- Route: a stage's Place has **Suggest**: the villages at its start and finish (OpenStreetMap Nominatim), offered as
  "Start – Finish" or either one, to pick from.
- New project: the country is typed by its name (or its code) and picked from a list of the countries found, each
  with its flag and its ISO code; no need to know the code.
- Terrain's view switch has Route's pictures too: Canopy (where the scenery's trees come from), Stage IR, Surface
  and Point cloud (to check the surface stretches against), besides Map, Terrain and 3D.
- **Painted lines** (`[road_lines]`, on by default; Terrain's Painted lines): white lines on the `TarmacSmooth`
  stretches, a continuous one along each edge (broken where a side road leaves) and, on a road 5 m wide or more, a
  centre line, dashed (3.5 m every 12.5 m), solid through bends tighter than 150 m radius and 30 m either side.
  Part of the terrain mesh (rows along each line in the road ribbon), surface code `RoadLine`, which drives as
  tarmac and which the builder draws in a paint texture.
- **Roadside** (`[roadside]`): stone **parapets** (pretiles) instead of guardrails above the sea (`parapets`,
  `guardrail_sea`); **rockfaces**: where a steep cut is bare rock (the scenery step's) or steeper than 60 degrees, the
  game's own boulders along its foot with box colliders instead of a masonry wall (`rockfaces`,
  `rockface_min_slope_deg`); guardrails also on the outside of bends tighter than 80 m where the ground falls 1 m
  (`guardrail_bend_radius_m`, `guardrail_bend_drop_m`); a gravel and dirt **strip** about 40 cm wide along the
  road's edge on the verge (`edge_strip_m`, surface code `VergeEdge`). Parapets and rockfaces are new kinds in the
  Terrain step (tick boxes, Add, the list and the map).
- **Terrain: Advanced settings** (folded under the roadside list): the painted centre line (auto, dashed, solid,
  none), its solid radius and least road width, the edge lines; guardrails on tight bends (radius, fall) and above the
  sea; the bare-rock slope for rockfaces; the gravel strip's width; whether concrete ditches drive as tarmac. Each
  into the stage file on Save (`[road_lines]`, `[roadside]`); Defaults takes them out of it.

- **Trees and buildings from LiDAR** (`[scenery]`, off unless enabled; the app's Terrain step): the real trees and
  buildings beside the road, found in a classified point cloud (tree tops, heights, crowns, kinds from the land
  cover; building footprints as boxes as high as found), drawn with the game's own tree meshes and as buildings in
  the Stage IR's objects. Only where the data is good enough (vegetation and building classes, 4 points/m² or
  more; checked again on the points), today Catalonia, France and Estonia; elsewhere the app and the build say why
  not. Drawn only within a chosen distance of the road (15-250 m) and never closer than 30 cm to the road's edge
  (a tree too close is turned or made smaller, a building trimmed, else left out); at most 800 trees, or 10,000 when
  the builder places the game's meshes by reference (its default; then also 30,000 grass clumps, 3,000 bushes and
  5,000 stones instead of 9,000, 120 and 1,500, and Terrain's estimate of what they add is ~200 bytes each). New
  providers: ICGC LiDAR Territorial 2021-2023 (point cloud) and Cobertes del Sòl 2024 (land cover, a new data
  kind); IGN LiDAR HD and Maa- ja Ruumiamet state their classes. A Catalan stage now also reads the point cloud for
  the road surface and centre line (the 1 km sheets are downloaded whole, about 350 MB each, and cached).
  Buildings are drawn as the game's own houses (Monte Carlo, Greece, France, Wales, Livigno, Sweden; the best fit
  of the palette's style, scaled to the piece), a grey box only where none fits. Ground cover (on by default with
  `[scenery]`): grass on the verge and within 12 m of the road, bushes and stones as the game's own tufts, boxthorn
  and rocks, drawn without a collider; bare rock found in the points is `GroundRock` ground with a rock texture.
  Temperate and boreal palettes of the game's French, Welsh, Italian and Swedish trees.
  Terrain shows what they cost (the LiDAR downloaded on this computer, about how much they add to the installed
  stage) and deletes the LiDAR download with a button (what was found in it stays). The point cloud files are kept
  once per project (`<project>/_lidar/`), shared by its stages: a 1 km sheet two stages pass near is downloaded once
  (a stage's own cache from before is moved in at its next build).
  LAZ point clouds (ICGC, Maa- ja Ruumiamet) are decompressed on all cores and only the fields read (a 400 MB ICGC
  tile: 2.5 s instead of 21 s) and sorted on a grid before the exact distance to the road (2.7 s instead of 11.5 s);
  a download cut short carries on where it stopped.

- **6 · Install** in the app: Install stage / Install all build each stage's ACR mod from its Stage IR with the
  bundled builder (`gen-ir-spec.ps1`, `mods/additive/build.ps1`, `install-ir-stages.ps1`, in the background with
  their output in the log) and install it in the game's `~mods` next to the other stage mods; Uninstall stage /
  Uninstall all take stages out again, Check tells whether other stage mods changed since. Each stage shows not
  installed, installed or out of date (its Stage IR built again since). The step lists what the
  builder needs (the game, PowerShell 7, .NET SDK 10, retoc, acr-mappings, the usmap of the game's build, the host
  level extracted from the game, the game closed) and reads the mappings or extracts the host level itself. In the
  menu the stages are listed under the project's name (the location row); ACR ids are the project's and the stage's
  names (`perafort` SS1: `PerafortSS1`). The sky is the sun of each stage's own place: its start, on a summer
  afternoon at the game's 15:59 by the local clock (the legal time there, summer time included, from tzdata). A stage
  installed with another sky shows as out of date. A gravel stage that is mostly `GravelFine` (the Greek stages'
  gravel) is drawn with their gravel road (Loutraki's), one that is mostly `GravelHard` with Wales' as before; the
  Road look column of 6 · Install shows the looks the stage's stretches are drawn with. The page also shows the menu's location (name, flag, surface) and each stage's name, length, surface
  and sky, and the selected stage's spec (the file the builder reads); specs in the builder's work folder without a
  built container (left from a build by hand) are left out of the install instead of failing it. A stage already
  installed whose Stage IR is gone (its project moved or deleted) stops Install and Uninstall before the builds, with
  what to do, instead of failing the install step at the end.
- Installed stages have a service park at the start of the road: the game's own park of the location whose road the
  stage is drawn with (Monte Carlo, Alsace, Greece, Wales or Sweden, by its road look; by its surface for Auto), on
  a levelled gravel pad beside the first gate, so the car waits in a park before the session instead of on the bare
  terrain. Stages installed before show as out of date.
- The log has a Copy button: the whole log to the clipboard, to paste in an issue.
- A Windows installer: a release (a pre-release too) gets `ACRMapGenerator-<version>-windows-x64-setup.exe`, built by
  CI (`.github/workflows/release.yml`, `packaging/acrmg.spec`, `packaging/acrmg.nsi`). No Python or uv needed. It needs
  no admin rights: it installs for the current user (`%LOCALAPPDATA%\Programs\ACR Map Generator`, a Start menu
  shortcut, Uninstall in Windows' apps list; not in Program Files, which it refuses) and shows the licence (MIT OR
  Apache-2.0), the version, the project's page and contact. A new version replaces the program files and leaves the
  user's things (projects, settings, the builder's work folder) as they are. The window is `ACRMapGenerator.exe`, the
  command line `acr-map-generator.exe` next to it. It holds the builder and the examples; Install still builds the
  builder's tools on the PC, as from the source tree, and the installer lists what that needs (PowerShell 7, .NET SDK
  10, Rust, the C++ Build Tools) with their download pages (prebuilt tools: #98). Not signed: Windows SmartScreen
  asks once.
- Settings: the game's folder (also used for the co-driver's voice) and the builder's work folder, which must be on
  the game's drive.

### Changed

- Paths and codes in the monospace font; the top bar's texts level with its buttons; dialogs' fields and the
  scrollbars dark with the dark theme (the scrollbars thin).
- **A project bar** over the steps: New project, Open, Save and Export KML, the project's name and stages, and
  "● unsaved" while there are edits to save. Save was only in Route's toolbar, though Terrain and Pacenotes make
  edits too ([projects](docs/projects.md#in-the-app)).
- On the map, finding a place sits at the top left, level with the view switch, the map's tools under it; + and −
  sit under the layers button.
- The elevation graph under the map shows in Terrain too, and can be hidden: G, or the map tools' graph button (Route,
  Terrain, Build; in Pacenotes it folds the timeline). The choice is kept between runs.
- The map's layers button and + / − start level with the left tools' first button.
- The map's tool group names easier to read; Pacenotes' player no longer covers the map's attribution.
- Pacenotes: with the surfaces shown (S, or the legend's tick), the road between the corners is in its surface's colour
  (as in Route) and the timeline has a band of them along its bottom.
- Pacenotes shows the start, finish and stop as Route does (its badges), and the stop on the timeline too.
- Pacenotes' timeline names each surface short (TS, GF, GH, as the map's badges), the whole name on the mouse over:
  changes close together no longer overlap.
- The panels' long help (Terrain's surfaces and roadside, Pacenotes' calls) is one line, the rest on the mouse over (ⓘ).
- The pacenotes' calls, Terrain's surfaces and its Placed list no longer scroll inside the panel: the panel scrolls.
- Deleting the project's LiDAR download is in Settings (with its size), no longer in Terrain's trees and buildings.
- Terrain: with trees and buildings ticked but not built yet, the panel says Build (5) places them (Show on the map
  comes after).
- Terrain: a roadside run picked in the Placed list (or a ditch on the map) glows on the map, whatever its kind.
- Terrain has Route's Fetch buttons too: after editing the line (L) or the edges (W) there, Fetch measures it again
  without going back to Route; the stage's roadside and views are read again after.
- Terrain's view switch (Terrain, Canopy, Stage IR...) no longer stays greyed out after a Save or an Open.
- The map asks again for a background tile that failed to load (up to 3 times), instead of leaving a grey square
  until the map moves.
- Terrain: adding a guardrail, ditch, wall, parapet or rockface by hand is in the map's tools (Roadside), each with a
  picture of it on the mouse over; the panel's part is Roadside, its Generate is Auto-place, and the list of what is
  placed folds.
- Terrain: the roadside placed on the map is built whatever kinds are ticked; the ticks choose what Generate places,
  and Generate replaces only those kinds' runs (the others', e.g. added by hand, stay). Was: a kind not ticked was
  kept but not built, drawn dashed.
- Terrain: adding beside the road, after the first click the run shows dashed on the side clicked, from there to the
  mouse, before the second click puts it.
- Route: the stage panel's Write stage file goes (Save keeps the edits, Build writes the stage file's route part);
  Stage file preview stays, and opens and closes the preview. With the preview open, the view switch sits over the map's part, not under the preview.
- Route, the location panel's Apply no longer saves: the name, description and author wait for Save like every
  other edit (a new name still asks before it moves the location's folder, on Save).
- The mouse over the stage's road on the map shows its place on the graph under the map (a line, the distance, the
  height and grade), as the mouse on the graph shows it on the map: Route, Terrain, Pacenotes (the timeline), Build.
- Fixed-width text in the app (paths, the log, the stage file) is in JetBrains Mono (bundled, SIL OFL 1.1).
- **6 · Install**: each stage's row has its own Install (Update when out of date) and Remove; the steps' line keeps
  Install all, Uninstall all and Check. What the builder needs is folded once everything is there.
- Each step's buttons (Fetch, Build, Install) sit at the right of the steps' line instead of a line of their own,
  so the map is taller; the hints that filled that line for Terrain and Pacenotes are in their panels already. Build's
  Draw the line button there goes (the panel's and the map's L do the same).
- Terrain edits the line (L) and the road's edges (W) too, as Route does, beside the guardrails, ditches and walls
  that go along them; its map tools show those two. Done with the line, the stage's stretches are read again along it.
  D measures there too, and Space held hides the roadside, the line and the edges.
- Pacenotes' map takes B (the background) and D (measure: a click on the road or a call then adds a point instead of
  opening its box), as Route's does.
- Measuring (D): each D starts a new measure (it went on from the last one), a right-click takes the last point away
  (as Backspace), and after Esc the status bar says that Esc again clears it.
- **The log** is a panel over the status bar, shown with the Log button beside Settings (or Ctrl+`) and as tall as
  dragged from its top edge (both kept); a dot on the button says there are new lines, in orange for a warning or an
  error. It was at the foot of the side panel, which it shared with every step; 6 · Install has no side panel now.
- **Terrain's changes wait for Save** (the roadside kinds and runs, painted lines, advanced settings, scenery), as
  Route's and Pacenotes' do: they are kept in a draft beside the stage file (`<stage>.terrain.~draft.toml`), counted
  in the unsaved mark, and Save puts them into the stage file. They went into it at once, so nothing showed them
  unsaved. Fetch and Build save first, as before ([stage-format](docs/stage-format.md#roadside-optional-off-unless-enabled-prototype)).
- **A road look per surface stretch** instead of one per stage: each stretch of `TarmacSmooth`, `GravelHard`,
  `GravelFine` or `SnowSweden` can look like one of the game's own stages' roads (`[route] look`,
  `[[route.surfaces]] look`; in the route file a word after the surface, `GravelHard wales`) while it drives as its
  surface. Terrain's surface stretches and Route's surface placemarks have a look menu beside the surface's; the
  stage-wide Road look is gone. The Stage IR's `surface_segments` carry each stretch's look and style, and the
  builder draws each road triangle in its stretch's style. An older stage file's `[install] road_look` is moved into
  the stretches when it is read (a single look such as `"greece"` meant gravel only)
  ([stage-format](docs/stage-format.md#road-looks)).
- **The road's shape**: the build follows a smooth curve through the line's vertices (centripetal Catmull-Rom, long
  straights held straight) instead of the polygon between them, and drops a vertex where the line turns back on itself
  (`core/curve.py`). The road's edges no longer take a tree's shadow in the imagery for the edge (the terrain's is kept
  there), move from the imagery's to the terrain's gradually, and keep together: the width changes by at most 0.5 m in
  20 m and the road's middle moves slowly, so a straight road has no S. On Perafort SS4 width changes of over 1 m in
  10 m went from 11.8 % of the road to none. Build again to apply ([how-it-works](docs/how-it-works.md#the-line)).
- **Road edges from the aerial imagery can be turned off** per stage (`[route] edges_from_imagery = false`; on by
  default): then the edges are the terrain's (DTM) only. Imagery differs by region (on a French stage 40 % of the
  image's edges looked like shadows, against 7-10 % on Perafort). The measured edges are the guide drawn by hand
  from (Route, W) and the edges of a side not drawn.
- The steps are Route, Terrain, Pacenotes, Menu, Build, Install (Ctrl+1 to Ctrl+6): Terrain comes right after Route,
  so what is beside the road (trees, guardrails, ditches, walls) is settled before the calls are made (#100).
- Roadside: a concrete-lined ditch drives as concrete (`DitchConcreteHard`, `PM_SurfaceTarmacSmooth`) instead of as
  the verge's gravel; `[roadside] ditch_concrete_hard = false` keeps the old one.

- The inside of a hairpin that climbs is one smooth surface: the road's height there blends the centre line's points
  round the bend that are about as near, instead of taking the nearest one's, which jumped from one to the next and
  left steps in the asphalt (thin triangles up to 50 degrees steep on the first stage; now none over 10). Straights
  and gentle bends keep their height (within 1 cm).
- The builder's work folder has no default any more (it was `builder\work` in the app's folder): 6 · Install asks for
  one, chosen in Settings (or `ACRXS_WORK`), on the game's drive and outside the app's folder. The app's folder is
  read only, and the Windows package's is replaced by the next version with everything in it.
- A start narrower than 4.5 m (the road 30 m either side of the line; Wales' stages average 4.5 m) is an error in the
  Build step's Start panel and marked "⚠ start" in 6 · Install, which asks before installing it: the game may not
  start the stage (#90). It was a line in the build log only. Move the start, or widen the road's edges there.
- Pacenotes: the changes wait for the project's Save, which puts them in use (`<stage>.pacenotes.json`) without
  writing over the version they come from; Keep… (Keep as version, was Save as) keeps them as a named version, Load puts one
  in use and Back (to version, was Revert) goes back to it, under a Versions heading in the panel. The step says
  "changed since <version>".
- Pacenote words reach the game (#88): the words said before a corner (Caution, Brake) and after it (OverCrest,
  KeepLeft, ...), and the calls without a corner, are in the game's pacenote table; the builder left them out.

### Fixed

- Windows: the command line stopped on a name with a letter the code page has not (e.g. `sources` on Czechia's
  ČÚZK) when its output went to a file or a pipe. Text is UTF-8 now: the output, what the app reads from the
  programs it runs, and the packaged programs (Python's UTF-8 mode) (#118).
- A stage file from before this release with roadside runs placed and every kind ticked off (`enabled = false`):
  Terrain showed the runs but the build left them out. Placed runs are built now, as Terrain shows them.
- Road edges drawn by hand (Route, W) in a tight hairpin: a cross-section of the line also crosses the edge drawn
  along the hairpin's other leg, and that one was sometimes taken, so the road's width jumped from 2 m to 13 m and
  back (the road mesh reached over to the other leg; guardrails and ditches zigzagged across). Each cross-section
  now takes the nearest crossing.
- Terrain, from the review of #87 (#100):
  - Changing the painted lines (`[road_lines]`) makes the Stage IR out of date, and so does a change of
    `export/road_lines.py`, `process/scenery.py` or `process/junctions.py`: Build did not rebuild it.
  - A placed run's ends land on the centre line samples they were placed at: written with 7 decimals, an end came
    back just short of its sample about half the time and left it out of the run.
  - A stage file that does not read shows its error in Terrain; the other stages keep working (before, none showed).
  - Generate places only the kinds ticked, and is off while none is: on a stage without `[roadside]` it placed every
    kind while the app showed them off.
  - Generate, the build and the package fall back to the same road width for a centre line without measured edges
    (half the stage's `road_width`; Generate used 3 m).
  - `docs/stage-format.md`: a concrete ditch drives as concrete; the caps on trees, grass, bushes and stones when the
    builder places the game's meshes by reference.
- Terrain's choices write the stage file one at a time: one made while the other was
  being written could be lost.
- The terrain mesh takes the road's surface, verge profile and verge look from the nearest centre line vertex, not
  the next one: a change of surface came up to a vertex early.
- Trees and buildings: the ICGC's model key points (class 8) are ground, and its overlap points (12) and own classes
  (75-77) no longer count as something above the ground. On Perafort SS1 the ground has 70 % more points, and the
  overlap points (a third of those read) no longer thin the vegetation's share of what stands on it (1164 trees
  instead of 1179, the same 54 buildings).

## [0.6.0] - 2026-12-07

### Added

- **The road's width from each edge** (#38): the left and right edges are measured on their own, from the aerial
  imagery where the road shows there (a clear change of colour, or a fainter one that keeps its place: a grassy
  track's ruts; not under trees; imagery of 50 cm or finer), else from the terrain as before; at least 3 m wide. On
  the Estonia test stage 61 % of the edges come from the imagery, and a narrow gravel road is now 3 m wide, not 7.
- **Drawing the road's edges** (Route, W): the edges as measured, blue from the imagery, orange from the terrain, with
  points on them to drag, as the line's (L): a smooth curve through them. A side once changed is the line drawn
  (green), all along; Fetch only measures them (the guide). An edit like the line's: Save writes it into the stage's
  route file (role `edge`), Revert drops it, Build carries it into the Stage IR.
- The road's edges on show: green in the 3D view and Drive (the Stage IR's), and those drawn on the map for the
  selected stage in every step; one road edges toggle in the map legends and the 3D view, and Space in Route hides
  them with the rest.
- **Play in the 3D view** (Pacenotes): the stage from above, following a see-through car (a hot hatch's size), with
  the calls' cards and the co-driver's voice as in Drive; Space plays there too.
- Estonia (#38): the Maa- ja Ruumiamet's 1 m terrain (DTM) and canopy height (nDSM) instead of Copernicus (30 m).
  The board publishes them per map sheet (5 km, 1 km) on its geoportal; the sheets come from the stage's L-EST97
  coordinates, and only the window needed is read from each file. Its open data licence: the credit names the day of
  Fetch.
- Estonia's classified point cloud (#38) for the road surface: each 1 km sheet the road comes near is downloaded
  whole (LAZ with no index, 25-50 MB a sheet, about 440 MB for a 7.7 km stage; kept in the project's cache), and the
  points near the road read from it. The Point cloud view shows the whole of the sheets downloaded.
- Catalonia (#70, #38): the ICGC's LiDAR terrain model (third coverage, 2021-2023, 50 cm) for terrain where Copernicus
  served: one COG for all of Catalonia per resolution (50 cm, 1 m, 5 m), read where the stage is from the coarsest
  that is as fine as the grid asked for. The ground under the trees, not their tops. CC BY 4.0. Its border
  (ES-CT) is Natural Earth's four Catalan provinces joined: scripts/make_borders.py joins the states of a region
  Natural Earth draws as several.
- Ditches lined with concrete (light grey) or gravel (brownish) in the game, shallower and gentler (about 12 cm,
  sides of about 15 degrees), their size following the real terrain: bigger along a higher cut and a steeper road,
  smaller along a low one. In Terrain a ditch clicked on the map or in the list shows its depth (by the terrain, or one of
  its own, 5-50 cm) and its lining (concrete, gravel or the stage's), each change into the stage file at once
  (`depth_m`, `finish` on its run; `[roadside] ditch_finish`, concrete by default). The map draws each ditch in its
  lining's colour.
- Roadside furniture (prototype, off unless the stage file has `[roadside] enabled = true`): ditches, guardrails and
  retaining walls placed by rules from the terrain model beside the road. A cut gets a ditch carved into the verge,
  a drop or a bridge a steel guardrail on a level shoulder, a steep cut a stone wall; side-road mouths are left open.
  The ditches are shallow (about 20 cm) and rounded, leave the road on a gentle curve, wander in depth and width
  along the road and fade in and out at their ends. A wall's top is one even line along it (no steps from piece to
  piece), at least 60 cm above the road also where its foot is lower. The guardrails' ends slope down into the
  ground, and the builder draws them with the game's own guardrail mesh and material. The guardrails and walls go
  in the stage IR's `objects` with box colliders. `roadside.geojson` beside the IR shows what was placed. Plausible,
  not surveyed; in towns the rules can still place a ditch or a wall where there is a pavement.
- Tarmac stages are drawn with Monte Carlo's asphalt (cracks, tyre marks; a neutral grey like the asphalt in the
  Catalan orthophotos) instead of the flatter Alsace asphalt.
- The Terrain step on the map: Generate places a stage's guardrails, ditches and walls by the rules and writes
  where they go into the stage file (`[roadside] runs`: kind, side, ends as lon/lat on the road); they show beside
  the road, an end dragged along it moves one, Add puts a new one (two clicks), right-click removes one, Ctrl+Z
  undoes. The build puts them exactly there (a ditch's depth and a wall's height still from the terrain); without
  `runs` it places them by the rules as before. Under them the map, the LiDAR terrain shaded (the cuts, banks and
  drops they go by) or the last build in 3D; Build's panel says what goes beside the road, with a way back to Terrain.
- The app's new Terrain step (4; Build is now 5, Install 6, Ctrl+1–6): per stage the road's look in the game per
  surface kind it has (asphalt: Monte Carlo, Alsace light or dark, Greece; gravel: Wales, Elatia, Greece's Loutraki;
  snow: Vargåsen, not yet seen in game), and whether the build adds guardrails, ditches and walls. Saved into the stage
  file at once (`road_look = { Tarmac = ..., Gravel = ... }` in `[install]`, the same values as Install's Road look;
  `[roadside]`), or with it when the stage has none yet; the next build and install use them. Each stretch of the
  road is drawn with its surface kind's look (a kind left on auto: the builder's own for it) and drives on its own
  surface; where the surface changes the new one starts as round patches with smooth edges that grow and merge over
  about 30 m, instead of a straight cut. The game's menu shows a mixed stage's real split (e.g. Tarmac 66 %, Gravel
  34 %) and each sector's surface, instead of 100 % of its main surface.
- Terrain's Road surfaces: the stretches of the route's surfaces, listed and drawn on the map in their colours. Detect
  suggests them from OSM's surface tags; then each stretch's surface is picked in the list, a change is dragged along
  the road, added (Add a change, then a click on the road) or removed (right-click), Ctrl+Z undoes. They are the
  route's surface placemarks, as Route's (one source): Save keeps them, Build writes them into the stage file.

### Changed

- Pacenotes: the car's dot on the map is drawn over the calls' labels.

## [0.5.0] - 2026-12-06

### Added

- **Finding a place** on the map (Ctrl+F, top right): a name, looked up in OpenStreetMap's Nominatim on Enter, or a
  position ("58.03, 26.48"); the map goes there, with a list to choose from when several places have the name.
- Wales (#38): the Welsh Government LiDAR (2020-2023, 1 m) for terrain, and for canopy as its surface model minus
  its terrain model; one COG each for all of Wales, read where the stage is. Open Government Licence v3.0.
- Terrain anywhere (#38): Copernicus DEM GLO-30 (30 m) where no national terrain serves, read from the public AWS
  COGs and warped to the stage's CRS. It is a surface model: under trees it gives the tree tops, so a forest road
  comes out too high; a fallback until the country has a provider. Selection now tries national providers (with an
  envelope) before worldwide ones, whatever the import order.
- A stage's terrain tiles, canopy tiles and vista are fetched again when the data source chosen for them changes
  (a country's own data added where Copernicus served, or a provider pinned): the tiles kept from the earlier
  source are dropped (were: kept, and taken for the new source's).
- Imagery outside France: Copernicus Sentinel-2 (10 m true colour, anywhere on land) where no aerial imagery
  serves. Fetch reads only the stage's tiles from the clearest recent scenes (under 5% cloud, sun at least 35° up),
  warped to the stage's CRS; the ground bake uses them as it uses IGN's.
- The map's background "Aerial / satellite" (was "IGN aerial (France)"): IGN's aerial imagery in France, elsewhere
  Sentinel-2, made by the app from the clearest scenes for the tiles in view only (from zoom 11, about 20 km across;
  enlarged past about 10 m a pixel) and kept in the app's cache folder; zoomed out further, the OSM map.
- A country's own backgrounds are in the layers menu while the map is over that country (IGN aerial and infrared in
  France); leaving it with one on goes back to Aerial / satellite. B switches between the map and the sharpest
  imagery there (the country's own aerial where there is one, else Aerial / satellite); was: the next background.
- Aerial imagery of more countries (#38), for the map background and the stages' ground: Switzerland (swisstopo, 10
  cm), Austria (basemap.at, 30 cm), Spain (PNOA, 25 cm), Czechia (ČÚZK, 25 cm), Estonia (Maa- ja Ruumiamet, 40 cm; its
  credit carries the day the imagery was fetched, as its licence asks), the USA without Alaska (USGS, about 1 m),
  Japan (GSI, 50 cm) and Québec (MRNF, 25 cm; its licence still to be confirmed). One row each in
  `sources/imagery/aerials.py`: the tiles the map shows are gathered and warped to the stage's CRS by Fetch. Licences
  and attribution: docs/data-sources.md, "Aerial imagery".
- Countries' borders (Natural Earth, public domain; `core/borders.py`, made by `scripts/make_borders.py`): a
  national source serves a stage whose centre is inside its country, not only inside its rectangle, and a new
  stage's country is told the same way (Geneva was France). The map lists a country's backgrounds, and B and the
  attribution follow it, while the map's centre is inside the border. A country's tiles are cut to its border on
  the map (IGN's are white beyond France and covered the Swiss imagery), and Sentinel-2 is made under the tiles
  across a border.
- The map's satellite background (Sentinel-2) comes quicker: its tiles around a project's stages are made in the
  background when the project opens, so the map shows them at once there; elsewhere twice as many are made at once.
- Where a country's imagery server fails during Fetch, the stage gets Sentinel-2 instead, with a warning (the
  manifest says which source was used and which one failed); was: Fetch stopped. The next build or Update tries
  that server first again, and the Stage IR is made again once its imagery comes. The app asks the server for one
  tile in the background when the project opens and when the stage is selected: once it answers, Route's checks
  say so and Fetch turns orange.

### Changed

- OSM roads come quicker: the app remembers how long each public Overpass server took on this machine and asks the
  fastest first (from Korea, one answered in 2 s where the first in the list took 30-50 s for the same roads); a
  server that answers with something other than data (an error page) is skipped. Drawing a line fetches the roads
  6 km around the points (was 3 km), so they are fetched again less often as the line grows.
- Fetch is offered again when only placemarks moved (a start, a surface change) with the line still inside the data:
  the stage file is written again by Fetch, and the calls and the build read it. Before, the old start stayed in use.
- Pacenotes says why there are no calls (e.g. too little road before the start) instead of staying at "computing the
  calls…".
- Editing the placemarks (E) shows them when they were hidden (M): before, they were edited unseen.
- A placemark put or moved more than 200 m from the selected stage's line is asked about first: it is likely meant
  for another stage (a start and surfaces put near a new stage had gone into another one).
- Too little road before the start (80 m) or after the stop (15 m) is an error in Route, saying what to move: there
  are no calls and no build without it. Before, it was a warning there (wrongly saying the build moved the start)
  and only Pacenotes failed.
- Pacenotes clears the calls of the stage shown before when the one chosen has none.
- Pacenotes: the location (its folder in the list) shows every stage's line, a click on one chooses it; before, the
  calls of the stage shown last stayed.
- A dialog (New project, Settings, About) no longer closes when text selected in it with the mouse is let go outside
  it: only a click on the dimmed backdrop closes it.
- Settings chooses the **work folder** (by default `%USERPROFILE%\ACR Map Generator`; Linux and macOS: in
  `Documents`); projects are kept in its `Projects` folder, so the work folder can also hold data shared by all
  projects (#64). A projects folder chosen before is read as the work folder. Projects left at the top of the work
  folder are still listed; the app asks once, when it opens, whether to move them into `Projects`. **Open** starts in
  the projects folder.
- A country's own map backgrounds are declared by its imagery provider (`SourceInfo.map_layers`), no longer written
  into the page: a country added with its aerial imagery gets the layers menu entries, B and "Aerial / satellite"
  without changing the app. France looks the same. Outside a country's area its tiles are no longer asked for (the
  page asked IGN for every tile, and the app checked IGN before making each Sentinel-2 tile anywhere), and its
  attribution is no longer shown there ("© IGN" over Wales).
- No focus box around the map once it is clicked.
- Ready for providers of other countries (#38): each kind's provider methods are written down
  (`core/registry.py`: grids, point clouds, imagery) and take the stage's CRS; reading COPC point clouds is shared
  (`core/copc.py`, LAS point formats 6 to 10, with the server's request limit per provider); grids from rasters in
  another CRS and canopy as surface minus terrain are shared (`core/warp.py`); a point cloud sparser than 8
  points/m² is read into 1 m cells (0.5 m as before for IGN). France gets the same results; the next build runs the
  point cloud step once more (from what it fetched, nothing downloaded) and the steps that use it (surface, centre
  line, Stage IR).
- The map's pictures from the stage's data (terrain, canopy, surface, point cloud) are warped to the map's projection
  when they are made, so they lie where they are on any grid: a national grid turned against north (the British grid
  in Wales, about 1.3°) showed as tiles shifted against each other and the roads. Made again once.
- The map no longer zooms in on a double-click (it did whenever no tool was on): zoom with the wheel or the +/- buttons.
- Imagery is fetched no finer than its source: each tier at the coarser of its own resolution and the source's
  (Sentinel-2: one 10 m tier). France is unchanged (25 cm and 1 m).
- No code outside the data providers assumes France any more ([#38](https://github.com/icq4ever/ACRMapGenerator/issues/38)).
  Providers declare their country, area and CRS. A new stage's working CRS is the official CRS of its location's
  country (a table of 22 countries in `core/crs.py`, e.g. EPSG:3067 in Finland even before a Finnish provider
  exists), else the terrain provider's, else the UTM zone (was: Lambert-93 in a box around France, else UTM).
  `[terrain] crs` may be left out and is then chosen the same way, at the start of the line (was: always EPSG:2154).
  The Stage IR's collision and vista `source` name the
  providers that were used (was: always IGN LiDAR HD). Existing stages rebuild their point cloud (from the cache),
  surface, centre line and Stage IR once.

## [0.4.0] - 2026-12-04

### Added

- [docs/projects.md](docs/projects.md): the idea of a project (location, stages, one line each, the data fetched
  around it, the steps) and what is in each folder, `build/` too.
- The steps in the order of the work: 1 Route, 2 Pacenotes, 3 Menu, 4 Build, 5 Install (Ctrl+1–5); was Route, Build,
  Pacenotes. The calls need only the line as fetched, so they come before the build; Build makes the Stage IR with
  them, last. Pacenotes' 3D and Drive build the stage's Stage IR (its terrain) when it has none or its line changed:
  they ask first, build in the background (about 30 s) and open once it is done; the calls in 3D are the ones being
  edited, not those of the last build.
- Delete stage (right-click a stage in the tree): struck through until Save, which puts the stage's folder into the
  recycle bin (Send2Trash); Keep stage takes it back before that.
- Fetch (Route): gets a stage's data around its line (terrain, OSM roads, canopy, point cloud, aerial imagery) and
  measures the line on it (the centre line step: the LiDAR suggestion and the stretches to check, listed in Route).
  On for a stage with no data yet or whose line changed: the data is downloaded again only where the line moved more
  than 10 m from where it was fetched (red dashes on the map); the stage shows in the tree as ○ (none) or ◐ (to
  update). Fetch all does every stage that needs it. Edits are saved first.
- Route's map views are Build's (Map, Terrain, Canopy, Stage IR, Surface, Point cloud, 3D), each on once the stage
  has what it shows: Fetch for the LiDAR pictures, Build for the road surface and the Stage IR.
- A line moved and fetched again: what was fetched around the earlier line stays on the map (terrain, canopy, point
  cloud); the build uses the data around the line now only. The point cloud's chunks are kept on the disk one by
  one, so a chunk read before is not asked for again (the server takes one request a second); a cache from before
  is split on the next fetch.

### Changed

- Editing the line in Route (L) works as refining it in Build: the vertices are fewer (more in bends), and the
  ones moved are joined by a smooth curve, not straight; the line between untouched ones stays as it was. Its ends
  still extend it (click one, then Shift+click the map).
- Double-click a vertex while editing the line (Route and Build): the line is rounded through it, where it is.
- Redo (Ctrl+Y or Ctrl+Shift+Z) in Route and Build: what Ctrl+Z undid, until the next edit. Undo and redo go on after a
  Save.
- Keys go where the mouse is: over the map, a field, list or button clicked before lets go of the focus, so the map's
  keys work; a checkbox or button clicked does not keep it (Space toggled the last checkbox clicked).
- Fetch buttons are orange while there is something to fetch.
- Route shows the selected stage's elevation under the map once it is fetched (the centre line's, as Build does):
  move over it to see the place on the map, click to go there.
- Route toolbar: Import is in New project (from a route file); New stage is on the location's right-click menu
  (and N); Show all goes (click the location); Export KML is at the right end.
- The line is the road: the build follows the line in the stage's route file as it is (no smoothing, kept to 0.1 m),
  in place of an OSM route through the stage file's waypoints with hand-drawn stretches. `[[route.waypoints]]` and
  `[[centreline.manual]]` are gone (a stage file with them is refused). The LiDAR search stays a suggestion.
- The data is fetched around the line (new step `reach`): while the line stays within 10 m of the line it was
  fetched around, refining it downloads nothing again.
- Build refines the line itself: a moved point or "Use" on a LiDAR suggestion changes the stage's line at once;
  Save keeps it, Update builds it. Build with unsaved changes asks to save first. "Back to automatic" is gone.
- Each stage's route in a file of its own, `<stage>/<stage>.route.geojson` (GeoJSON: its line, its marks, its side
  roads and zones, its code, place and colour; [docs/projects.md](docs/projects.md#route-files)), in place of one
  KML for the whole project (`<location>.acrmg.kml`). 0.3.0 projects are not converted (Import their KML again).
  Route files (KML, KMZ, GPX, GeoJSON) are only read, by Import.
- One Save: Save (Ctrl+S) writes the route and the pacenotes changed in Pacenotes together (over the named version in
  use, else in use only). Pacenotes keeps Save as, Load and Revert; its own Save button goes.
- Export KML writes all the location's stages as one KML, as they are now: one folder per stage with its line (in
  its colour) and its placemarks, without the side roads; Import makes the same project of it again. (Was: the built stages'
  centre lines with start, finish and stop only.)
- The location's description is kept in the project file (`[project] description`).
- `examples/la_fauge/`: the stages' route files, and the route file it was imported from as `la_fauge.kml`.
- Editing a line (L), extending it takes a click on its start or end (now larger points; the one chosen stays chosen
  as the line grows), then a Shift+click on the map, 1 km at most at a time (a farther click says so). Was: any click
  away from the line added a leg along the roads, to whichever end was nearer. A click made to pan or to let go of
  something did it without a word: kilometres, once (la_fauge SS2, 1.95 km before its start).

## [0.3.0] - 2026-12-04

Your work moves out of the source tree into projects ([docs/projects.md](docs/projects.md)). 0.2.0 work is moved in
on the first start.

### Added

- Projects: one folder per location, `<location>/` with its project file `<location>.acrmg` (was `location.toml`; now
  with `app_version`, the app that saved it last), its route file `<location>.acrmg.kml`, and one folder per stage,
  `<stage>/` with `<stage>.toml`, its pacenote files, its build (`build/`, was `data/<stage>/`) and its Stage IRs
  (`stage_ir/<IR id>/`, was `out/<location>/stage_ir/`). Roads for drawing are in `_draw/`.
- The projects folder, outside the source tree: by default `%USERPROFILE%\ACR Map Generator` on Windows (outside
  what OneDrive syncs by default), `~/Documents/ACR Map Generator` on Linux and macOS. A project opened from
  elsewhere works where it is and is remembered. The co-driver's recordings, the Piper voices, local menu images and
  the settings are in the app data folder (Windows `%LOCALAPPDATA%\ACRMapGenerator`).
- 0.2.0 work moved in on the first start (app or command line): each `locations/<location>/` with its `data/` and
  `out/` folders into a project, and `data/codriver/`, `data/tts/`, `local/` into the app data folder. Everything is
  copied and checked (every file, its size) before the old folders are removed; when anything fails, nothing is
  removed and nothing half-made is left.
- App: **New project** (a name and a country), **Import** (a route file, KML, KMZ, GPX or GeoJSON, becomes a new
  project; the file is only read), **Open** (a project's `.acrmg` file; no other file), and **Settings** with the
  projects folder. Changing it asks whether to move or copy the projects there (all of each, builds included);
  refused while a build runs; nothing changes when it fails half-way.
- App: opening a project warns when it is in a folder OneDrive syncs, or was saved by a newer version of the app.
- App: switching to another project with edits not saved asks first.
- The project list, last opened first.
- One record of what was downloaded for a project, and when: `.manifest.json` in the project folder (hidden on
  Windows), in place of a `<source>.request.json` beside each download (old ones are moved in).

### Changed

- Examples are projects: `examples/la_fauge/` (`la_fauge.acrmg`, `la_fauge.acrmg.kml`, `ss1/ss1.toml`, ...) and
  `examples/corsica/`; copy one into the projects folder to use it.
- `locations/` in the source tree keeps only the stage template and the licence.

### Removed

- App: Save as. A project is moved or copied with the projects folder (Settings), or by hand as a zip.

### Added (Linux)

- The app runs on Linux: `--extra gui` installs pywebview's Qt backend there (Qt WebEngine, from wheels), and
  closing with a build running or edits not saved asks first, as on Windows (a Qt message box; was: closed at once).
- The co-driver's voice in step 3's Drive on Linux: the calls read with [Piper](https://github.com/OHF-Voice/piper1-gpl)
  voices, neural text-to-speech run on this machine (`--extra gui` installs it there; `acr-map-generator tts-voice`
  fetches a British voice, northern English male (its recordings CC BY-SA 4.0), into `tts/` in the app data folder,
  about 60 MB, or the ones named; `--list` shows the English ones). Without it, the voice list offers to download it
  from the app.
  Without a Piper voice, [espeak-ng](https://github.com/espeak-ng/espeak-ng) when it is installed. Calls are read one
  after another, as with the Windows voices.

## [0.2.0] - 2026-12-01

### Added

- App, step 1: the location panel's Apply saves at once (was: only into the app, Save to write it). A new name asks
  first, as it moves the location's folder; other edits not saved yet go with it, after a question.
- App: renaming a stage (its code, e.g. SS1 to SS4) moves it on the next Save, after the same confirmation as a
  renamed location: `<stage>.toml` and its `<stage>.*` files, its data, its Stage IR (and the Stage IR id when it was
  the stage id), and its `[stage]` names and `[event] code` (was: a new stage file and data, the old ones left
  behind).
- `location.toml` has the location's `[author]` (name, optional email and url), the route file's author: written by
  the import for a new location (or one without it), kept the same as the route file's by the app's Save. The stage
  files keep it in `[source]` too.
- App: `acr-map-generator-gui <folder>` opens the route file in a location's folder (its saved copy
  `<name>.acrmg.kml` first), e.g. `acr-map-generator-gui locations/fr_la_fauge`.
- App: Save is on for a route file opened that is not the project's saved one yet, even with no edit (it makes
  `locations/<location>/<location>.acrmg.kml`).
- App, Save: the route file goes into the location's folder, `locations/<location>/<location>.acrmg.kml`, with the
  stage files (was: `<name>.acrmg.kml` beside the file opened). Opening a route file whose location has that saved
  file opens the saved one (the file label says so).
- App: renaming the location (its name, so its id) moves it on the next Save, after a confirmation that warns about
  a stage installed in the game under the old name: `locations/<old>/` becomes `locations/<new>/`, and with it the
  stage ids, their `data/` folders, Stage IR ids that were the stage ids, the stage id in the pacenote files and the
  saved route file. Writing a stage file before that Save is refused (it would start a second location).
- The KML files the app writes (Save's `<name>.acrmg.kml`, Export KML) name it in the document's `ExtendedData`:
  `generator` ("ACR Map Generator <version>") and `generator_url`. Other `Data` entries are kept.
- Example `examples/fr_la_fauge/`: a route file with three stages (SS1 Maurines, SS2, SS3) with timing points, surface
  tags and side roads, in place of `examples/lozere_maurines.kml`, and its stage files (with centre line stretches
  drawn by hand, and SS2's pacenote edits), for reference. `stages/lozere_maurines.toml` is gone: the docs'
  route-to-stage example and the tests use `examples/fr_la_fauge/ss1.toml`.
- App, Save: the route file opened is only read; Save writes `<name>.acrmg.kml` beside it (`.acrmg.kmz` for a KMZ,
  a GPX or GeoJSON too) and the app then works on that copy. A copy from an earlier save is replaced only when
  confirmed. (Was: the file itself, with a `.bak`.)
- App: after a build, and after each hand edit of the centre line in step 2, the stage's line in the route (step 1;
  the KML on Save) becomes the built centre line, simplified (0.5 m). The stage file does not change with it, so
  nothing needs building again.
- App step 2: the surface tags can be moved along the built line (drag) or removed (right-click), as in step 1:
  into the route (Save writes the KML), used by the next Update.
- App step 2, Surface view: the centre line the build uses, in yellow over the surface; holding Space hides the lines,
  the surface stays.
- App step 2, drawing the centre line: its two ends can be moved too (the line then starts or ends where they
  are dropped).
- App step 3: a call of words alone, with no corner ("caution, jump", "keep middle"): "words only" when
  adding a call; in the Stage IR a `note` token (not passed to the game by the builder yet). On the cards the words
  before and after a corner are plain (not raised or lowered), and their lines stay even when empty.
- App step 3: the call cards (map and drive) follow the legend too: the notation (→ +, ᴸᵍ4⁻, > DC @Jct /Cr) or the
  words. While playing, the list marks the call the car is at and scrolls to it.
- App step 3: the calls are written in the pacenote notation by default (`!ᴸᵍ4R⁻ → SqL DC /Cr + 5R  100`: → into,
  + and, ⁺ ⁻ plus / minus above, @ places, / ground, short names such as Jct, Cr, KpL; the wiki's Pacenotes page
  explains it). "Spell out (for newcomers)" in the legend writes them as the co-driver says them instead.
- App step 3: while the calls play on the map the car stays in the middle and the map slides under it, smoothly (the
  car moves between the line's points; a move's end only every 0.3 s). Linked corners sit side by side in their card
  ("4R into 3L and 5R").
- App step 3, Map: while the calls play, their cards stack bottom right (the one just passed, the one being read,
  the next two), as Drive's; a right-click opens one. The voice list is in the map's player too, the same as Drive's.
- App step 3: the calls play on the map too (Space or the play button): a car marker goes along the road at the speed of
  its bends, the map follows, and the co-driver reads them. Map and Drive share the voice, the place and the playing:
  switching while it runs goes on from there. On the timeline the car shows on the height line with its height and
  grade.
- App: Export KML (beside Save) writes the file's built stages to a clean KML to share (Google Earth, My Maps): each
  stage's centre line as the build refined it, with its start, finish and stop only (no calls, no surface tags).
- App step 3: Map | 3D | Drive: 3D shows the stage from above with every call on the road (orbit with the mouse);
  the timeline moves the view there; Space starts driving from where it looks.
- App step 3: a timeline under the map and the drive: the stage's height from start to finish with its calls (in their
  grade's colour), the surfaces, start and finish, and the car while driving; move over it to see the place, click
  to go there. Crests and dips before a corner show at a glance.
- App step 1: the legend's side roads row shows or hides them on the map. The About box shows the app's icon.
- Pacenotes: the corner's shape has its own choices beside the cut: length (short, long, very long) and how it
  changes (tightens, opens, late, tightens to 1-5); said after the grade and before the cut, as in the game's own
  stages ("long, tightens late, don't cut"). They go to the game as modifiers; the shape words leave the word lists
  and earlier edits move over.
- Pacenotes are said in the game's order: caution and brake before the corner, then the corner, its shape (opens,
  tightens, long), the cut, and the other words ("caution, brake, hairpin left, opens, don't cut, slow down"),
  counted in the game's own stages. The grade list goes gentlest to tightest: flat, kink, 6 .. 1, square, open
  hairpin, hairpin, acute hairpin, sudden, then the special ones.
- Pacenotes: how the next corner follows a call can be chosen in its box (into, and, or a call of its own); the
  builder says the chosen conjunction. Without a choice, linked corners say into or and by the gap (15 m), as
  the builder does. In the game's own stages into, and and separate calls overlap a lot by distance (straight
  medians 4, 8, 24 m), so it is left to the ear.
- The game's own co-driver in the 3D drive: `acr-map-generator codriver-voice` extracts the recorded calls from your
  Assetto Corsa Rally install (tools/codriver-voice, .NET) into data/codriver/; the voice list then offers "ACR 03"..
  and a call plays as the game's recordings, pairs first ("Into-Right2", "Left4-DontCut") by their place in the
  sentence. GO and "stop at the marshals" too.
- Pacenotes: a hairpin as wide as the open hairpins of the game's own stages (13 m or more) is offered as one: "?" on
  its label and a button in its box. Measured against the stock tables; kinks and flats can't be told from 6s.
- Pacenotes take the game's other corners: flat, kink, acute / open hairpin, sudden, and the special ones with more
  than one bend (kinks, left-right, chicanes); plus / minus on the grade; and the cut as a choice (DC, cut, small,
  big, cut in) instead of a don't-cut box. The word lists lose the cut words (now the choice), "Dont" and two
  words the game has no recording for; earlier edits move over. Notes on the game's tokens: devnote (local).
- Calls are written as the game shows and says them: the grade first, then the side ("2R", "HPL", "SQR"), DC for
  don't cut; on the map, in the list, in 3D, in the build view, and read aloud as "two right".
- App step 3: **Drive** (over the map) runs the stage in 3D with the calls: each corner as a strip on the road in its
  grade's colour with a label, the next three calls as roadbook cards over the road (visual pacenotes; linked
  corners show "into", the call being read is lit), the co-driver's voice if wanted (Windows voices through the app,
  or the page's; the voice can be chosen), and an
  auto speed that slows for the bends. C stops and opens the call there to change it, or adds one (Recce); the
  change goes to the same edits as the map's. Space plays / pauses, ← → jump 50 m.
  The drive starts on the start line; Play there counts down first (3, 2, 1, GO; an option, kept).
  The drive's controls sit in one bar at the bottom, with icons; the roadbook arrows turn on an arc (a hairpin
  comes back beside its stem).
  A minimap in the corner: the stage from above (the aerial imagery, the road, the corners in their colours) around
  the car, turning with it so the way ahead is up; a click on it goes there; it can be turned off.
  Over the finish line: FINISH on the screen, "stop at the marshal" from the co-driver, and the car slows to a stop
  at the end of the road.
- App step 3: the co-driver's words to add after a corner are picked from tabs by category (warnings, turn, road,
  landmarks) or found by typing; the box stays open while words are added.
- App step 3: pacenote changes are not saved at once any more. They wait in a temporary file
  (`stages/<id>.pacenotes.~draft.json`, git-ignored, kept across restarts) until **Save** writes them under the
  version's name (or asks for one) and puts them in use; Save as takes a new name, Revert drops them. The panel says
  which version is in use and whether there are changes not saved; closing the app warns about them.
- App step 3: the surfaces along the road, as the build uses them: a tag where each starts on the map and a row in the
  list of calls ("GravelHard from here"), shown or hidden with a legend checkbox (kept between runs).
- Pacenote edits live beside the stage file, `stages/<id>.pacenotes.json` (they change often; the stage file stays
  as it is), with named versions `stages/<id>.pacenotes.<name>.json`: app step 3 keeps the edits in use under a name
  (Save as) and puts a version back in use (Load, Ctrl+Z undoes). Edits in the stage file move there on the first
  save.
- App step 3: a call's label can be dragged along the road to move the call (grade, direction and words go with
  it); the popup adds the game's own co-driver words after a corner (warnings, turn and road details, landmarks:
  `AtJunction`, `Tightens`, `OverCrest`, `OnGravel`, ... from `DT_PacenoteTokens_EA`), saved as `extras` and written
  to the IR's tokens (the builder does not say them yet).
- App step 3, Pacenotes: the co-driver's calls on the map, computed from the line the build uses, coloured by
  grade and labelled (L4, R2, HP), with the list of calls. A click on a call changes its grade, direction or don't
  cut, or removes it; a click on the road adds a call where none was found. Each change is saved in the stage file
  at once (`[[pacenotes.edits]]`, by the corner's point, so it holds after a new build) and goes into the game
  with the next Update; Ctrl+Z undoes.
- Side roads and junction corners in the game (#20): the surface step labels each road cell with the surface of
  the nearest line (the route's at that point, a side road's own), and the Stage IR's collision mesh makes the road
  found as an area road too, with the 1 m grid around it. No IR or builder change: it is the same mesh with more
  road. La Fauge SS2: 1.12 M triangles (tarmac 65 k, gravel 35 k).
- Side roads as long as they can be seen (#20): a side_candidates step takes OSM's side roads to 200 m, the canopy
  is fetched around them, and the junctions step keeps the first 40 m of each and then cuts where the road goes
  into the woods (trees over 3 m on half its width, 4 m either side) or out of sight of a driver at the junction
  (the terrain in the way). Open, flat country gets long side roads, the woods short ones, with no zone drawn. App
  step 1 fills side roads from the last build's lengths (zones and the route file's own still win).
- GUI: a side road drawn by hand (A, the map's A tool or +Draw on the sideRoads folder), in step 1 and step 2: it
  starts on the route or on a side road (snapped there), then its points; its settings open when it is done.
  Ctrl+Z takes it back (#20).
- Road surface as an area (first cut, #20): a surface step grows the road from the OSM lines (route and side roads)
  over the point cloud's ground intensity, so junction corners, widenings and lay-bys come out as they are; under
  trees (few ground points) a band along the line. GUI: a Surface view in step 2 (on the point cloud) and in step
  1's switch. Switching between step 1 and step 2 keeps the map where it is.
- Side roads are cut where they fork: the piece to the fork, then each branch as a side road of its own from the
  fork, with its own name and surface (a track off a lane gets gravel, the lane keeps tarmac). In the route file a
  line starting on another side road is a branch of it. Lengthening a piece that forks takes its branches on (its
  length is then the reach from its start); a surface set by hand stays on its piece. The settings popup stays
  open after a change (#20). La Fauge SS1: 44 pieces at 22 junctions.
- GUI: Ctrl+Z undoes side-road edits too (remove, surface, length, zones, +OSM, Refill), in step 1 and step 2 (#20).
- GUI step 1: a switch over the map (Map / Terrain / Canopy / Point cloud) shows the built stage's LiDAR pictures
  under the route, one at a time, like step 2's; in step with the layers menu.
- GUI step 2: the side roads shown are the ones the next Update uses (step 1's, edited or not), drawn like in step 1
  and editable the same way: a click opens their settings (surface, length, remove). Without them yet, those of
  the last build show (#20).
- GUI step 1: a click on a side road on the map opens its settings there (surface, length, remove), for every
  side road under the pointer at a fork; the tree opens to it and marks it (#20).
- Lengthening a side road (its length in the tree, or a zone) grows every branch from its junction going its way,
  not just the one it was on: a road that forks into a spur and the road straight on gets both, in place of the
  old ones; a surface set by hand stays (#20).
- Side roads that meet (a triangle junction, two lanes into one road): the road they share is drawn once and the
  later one stops where it joins it; a leg that only leads back to the route over covered roads is dropped. Zones
  set the length when the side roads are found. App step 1: +OSM on the sideRoads folder adds the side roads OSM
  has that the list lacks; Refill fills it again from OSM (zones kept) (#20).
- GUI step 1: the layers menu has the built stage's LiDAR pictures (terrain shaded, vegetation, point cloud) under
  the route, to draw the line and the side roads against them; a stage not built yet says to build it first.
- Side roads that fork within their length: each branch is followed on to the length (one side road per branch,
  from the route's junction; at most 8 per road). La Fauge SS1: 35 side roads at 22 junctions (24 before) (#20).
- GUI step 2, Canopy view: the vegetation along the route from the canopy step (IGN LiDAR HD canopy height), green
  by height (shrubs light, trees darker, nothing under 0.5 m), with the line and the stretches the build treats as
  road under trees.
- Side-road zones and lengths: a polygon in the sideRoads folder named with a length (`150 m`) makes the side
  roads whose junction is in it reach that length, traced again along OSM (open, flat country shows them far). App
  step 1: Z draws a zone (click the corners, close it, give the length), click a zone to change its length,
  right-click to remove it; each side road has its own length in the tree (a hand-drawn one is only cut) (#20).
- Side road surfaces: the last word of a side road's name in the route file (`Chemin du Col GravelHard`), filled in
  from OSM like the route's (surface tag, else the road type); `surface` in `[[junctions.side_roads]]`. The app
  draws each side road in its surface's colour inside an orange casing and has a surface choice per side road in
  the tree (#20).
- GUI step 1: side roads. A stage without a sideRoads folder is filled in from OSM (roads a car can use, first
  40 m) when its roads are matched; they show on the map (orange, a dot at the tape) and in the tree, right-click
  removes one, and Save writes them into the stage's folder as `sideRoads`. Until saved they still go to the stage
  file (#20).
- Route files: a stage folder may hold a `sideRoads` sub-folder (side roads at its junctions, each from the junction
  to the tape) and a `route` sub-folder (its line and placemarks). The side roads go to the stage file's new
  `[junctions]` (`from_file`, `[[junctions.side_roads]]`) and the junctions step uses them instead of OSM (#20).
- Junctions: a junctions step finds where an OSM road leaves the route and keeps that side road's first 40 m
  (to the tape; shorter where it ends). Paths and bridleways are found but off. The point cloud is read
  along the kept side roads too. GUI step 2 draws them (orange; paths dashed grey; a dot at the tape) with a
  legend checkbox. La Fauge SS1 has 22 junctions, SS2 26, SS3 11. Not in the Stage IR yet.
- App icon: a folded map (forest, river, roads) with a roadbook tulip and the call R3 (`assets/icon/`: SVG
  sources and PNGs); the GUI window and its page use it, and the README shows it.
- GUI (preview, `uv run --extra gui acr-map-generator-gui [file]`): a route file as a folder tree (location,
  stages, line and placemarks) and a map of all its stages, matched to OSM roads in the background; per stage the
  route coloured by surface, OSM's surfaces, timing badges (S, 1, 2, F, STOP) and surface tags, warnings, the
  stage file preview and writing it. OpenStreetMap, IGN aerial and IGN infrared backgrounds; keys R (route),
  M (marks), B (background), Space held (hide the overlays), D (tape measure, snapping to the route and giving the
  distance along it). Warnings and errors that know their place show it on the map when clicked. Resizable side
  panel.
- GUI editing: E edits a stage's placemarks (drag to move, right-click to delete, click the map to add start,
  split, finish, stop or a surface), L its line (drag points, drag the middle points to add one, right-click to
  delete); every change is matched to the roads again; Ctrl+Z undoes. "Save KML…" writes the route file with the
  edits (`core/kml_edit.py`: from a KML or KMZ only the edited stages' placemarks and line change; folders, styles
  and notes stay), "Write stage file" uses them too. Surface colours close to the real surface (dark grey tarmac,
  dark / light brown gravel, pale grey snow) on a contrasting casing; the drawn line as an optional layer.
- GUI saving: "Save" (Ctrl+S) writes the edits into the open KML or KMZ (the first time the file as it was is
  kept as `<name>.bak`), "Save as…" to a new file, which the window then works on. A click on a placemark while
  editing changes its kind (timing or surface) or deletes it. The browser's own right-click menu and reload keys
  are off (they would lose unsaved edits). The window keeps its own browser data in
  `%LOCALAPPDATA%/ACRMapGenerator/webview` (settings such as the panel width persist).
- GUI stage colours: all stages in one colour (default Google Earth's yellow, a view setting), or each in its own:
  the line colour from the KML's styles, changed with a picker in the tree and saved as the line's `LineStyle`.
- GUI stage names: double-click a stage in the tree (or F2) to rename it; saved into the KML (the folder, or the
  line and its placemarks' stage code) and giving the stage file id of the new name.
- GUI new stages: "New stage" (N) asks for a name, then each click on the map adds a point and the leg from the last
  one follows the OSM roads (F: straight lines; Backspace takes a leg back, Enter or a double-click finishes, Esc
  cancels; `process/draw.py`). The new stage is matched like the others and saved into the KML as a new folder.
- GUI surfaces from OSM as placemarks: "Add as placemarks" turns all of OSM's surface changes into placemarks; while
  editing (E), OSM's changes without a placemark show faint and a click adds one. Without a surface placemark at the
  line start, the start surface is OSM's there.
- GUI location: the route file is the location; a click on it in the tree edits its name (the KML document's name;
  the location id and every stage file id follow) and description (the document's description), saved into the file.
- Stage places: a stage folder may be named with the stage code only and give the place in its description
  (folder `SS1`, description `Maurines`). The GUI shows the code in bold and the place light, edits the place in the
  stage panel (saved as the folder's description), and asks a new stage for its code and place.
- Route file author: a name or nickname, and optionally an email and a website, edited in the GUI's location
  panel; saved as the KML document's `atom:author` / `atom:link` and written into the stage files' `[source]`
  (`author`, `author_email`, `author_url`).
- GUI: the app's name and version, a GitHub link (opened in the system browser) and an About box (author,
  repository, licences, data credits) at the top right; a toolbar; a status bar.
- GUI steps: 1 Route, 2 Build, 3 Pacenotes, 4 Menu, 5 Install on the top line (Ctrl+1–5), each with its own toolbar
  below; the stage tree stays. Only Route is there yet; the others say what they will do.
- GUI step 2, Build: "Build stage" / "Build all" write the stage file from the route and run the build in the
  background (progress per step and of the downloads in the status bar and the panel, Cancel stops before the next
  step). The map shows the LiDAR centre line coloured by road width, grade or road bed found, the OSM route dashed,
  bridged spans, the timing points on it and the start as built; the panel says why a start does not fit (straight,
  level, wide enough) and where the first straight, level spot is. The elevation profile under the map follows the
  pointer. The tree marks each stage built, out of date or not built.
- GUI step 2 shows the stage's placemarks (all before a build; the surfaces after, with the timing on the centre
  line), and "Put the start placemark here" moves the start placemark to where the build starts the stage (or to
  the first straight, level spot when none fits); Build again to use it.
- GUI step 2 shows the Stage IR (Show: Stage IR): the road edges and every gate as the game gets them, the timing
  gates, the stop zone, surface stretches, bridged spans, steep gate steps and the pacenote calls; the panel sums it
  up (timed length, surface mix, gates, terrain size, calls) and lists the calls.
- GUI layers box: the backgrounds and "Surfaces from OSM" (R and M toggle the route and the placemarks; the drawn
  line and the all-stages overlay are gone from it); in step 2 it holds Colour by (road width, grade, road bed).
  Step 2's view (Centre line, Stage IR, 3D) is a switch at the top of the map, the same over the 3D view.
- GUI step 2, Show: 3D: the Stage IR's terrain and road (collision mesh) with the aerial imagery draped over it, the
  distant terrain around, the centre line, gates, timing gates and steep gate steps. Orbit with the mouse
  (double-click centres on a spot) or Drive along the centre line at eye height (Space plays / pauses, speed,
  position). The ground texture is made once from the imagery tiles (`data/<stage>/viewer/`). three.js 0.160.0 is
  bundled (MIT). With no stage selected, 3D shows every built stage of the file together.
- GUI step 2, Point cloud view: the ground intensity along the open road over the map, with the LiDAR centre line
  and the OSM road, to see where the road really is.
- GUI step 2, Terrain view: the 0.5 m LiDAR terrain along the route, shaded (ground only: road cuts, banks and
  ditches show), with the line the build uses and the OSM road. Under a closed canopy the terrain is interpolated
  (large triangles) and shows no road.
- GUI step 2, LiDAR suggestion: the line the terrain search finds, blue dashed on the Centre line and Terrain
  views; the Line panel lists the stretches where it differs from the line by more than 1.5 m, and "Use" makes one
  a hand-drawn stretch.
- GUI step 2, Line: the stretches worth checking (off OSM with no road seen, no road bed, under trees; click to see
  them) and "Draw the line" (L, also in the toolbar): the centre line as vertices, edited like the route line in
  every 2D view (drag a vertex, drag a faint middle point to add one, right-click to delete, Ctrl+Z, "Back to
  automatic"). Each change is saved as hand-drawn stretches and the centre line is computed again at once (about a
  second); Build updates the game files. A note over the map says which line the build uses and when the game files
  (Stage IR) are older than it. R, M and E are hidden in step 2.
- GUI line editing (L) extends a line: a click on the map away from it adds a leg from the nearer end (start or
  end) to there, along the roads (F: straight).
- import-route reuses the roads it fetched for the same area within 7 days (`data/<stage>/import/`).
- Overpass: when a server cannot be reached (10 s) or stays busy, the next public instance is tried
  (overpass-api.de, overpass.openstreetmap.fr, overpass.private.coffee, overpass.kumi.systems);
  `ACRMG_OVERPASS_URL` replaces the list.

### Changed

- The La Fauge example is `examples/la_fauge/` (was `examples/fr_la_fauge/`): its title is "La Fauge", without the
  country, and its stage ids `la_fauge_ss1` .. `ss3`.
- App, Save: a stage folder named "SS1 Maurines" is written as the folder "SS1" with the description "Maurines"
  (the code and the place each in its own field; read back the same). Both shapes are still read; looking a stage up
  by "SS1 Maurines" (`--pick`, the app) still finds the folder "SS1".
- Stage IR `location.name` is the location's name as written (was `"<name>, <country>"`; the builder took the text
  before the comma, so the menu is the same). The country is `location.country`, shown by its flag: leave it out of
  the name.
- The Stage IRs go to `out/<location>/stage_ir/<IR id>/` (was `data/<stage>/stage_ir/<IR id>/`): `out/` holds the
  results, `data/` only the cache, `locations/` what you make. The builder takes the IR folder from there
  (`gen-ir-spec.ps1 -Ir ..\out\<location>\stage_ir\<id>`). Renaming a location moves `out/<location>/` too. To
  move Stage IRs built before: move each `data/<stage>/stage_ir/<IR id>/` to `out/<location>/stage_ir/`, or build
  again.
- **Stage files live in locations.** `stages/<id>.toml` is replaced by `locations/<location>/`: the location's
  `location.toml` (`[location]`: id, menu name, country; schema `acrmg/location`), and one `<stage>.toml` per stage,
  whose stage id is `<location>_<stage>` (`locations/fr_la_fauge/ss1.toml` is `fr_la_fauge_ss1`, as `import-route
  --all` named them already). What belongs to a stage sits beside it and starts with its name
  (`ss2.pacenotes.json`, `ss1.art.png`); the location's `logo.png` and `tile.png` are in the folder too.
  `locations/` is your own workspace and git-ignored (only `_template.toml`, `LICENSE` and `README.md` are tracked);
  stages to share go in `examples/<location>/`, in the same layout. A stage file that still has its own `[location]`
  reads, as long as it agrees with `location.toml`. To move a stage file of before: put it in
  `locations/<location>/` named after the rest of its id, move its `[location]` into that folder's `location.toml`,
  and rename its `data/<id>/` folder if the id changed. `new <id>` takes `--location`.
- The Tour de Corse 1998 SS8 stage is the example `examples/corsica/ss8.toml`, stage id `corsica_ss8` (was
  `tdc1998_ss8_muracciole_noceta`; its Stage IR id `corsica_muracciole_noceta` is unchanged).
- The stage package (terrain glb tiles for the Blender viewer) is optional and off by default: the template has
  `[export.package]` commented out and the stage files here no longer have it, so a build no longer remakes it.
  Add the section with an `id` to get one. The app's 3D view and Drive show the Stage IR; Blender is no longer listed
  as a requirement.
- GUI map tools in three groups (View: route, placemarks; Edit: placemarks, line, add a side road, zone; Tools:
  measure, background), as icons with their key in the corner. While a mode takes the map's clicks a band at the
  bottom of the map says which and how to finish or leave it.
- Downloads stopped half-way leave nothing broken: terrain, canopy and imagery tiles are written beside the file
  and swapped in whole (the point cloud cache already was). GUI: closing the window while a build runs or with
  unsaved edits asks first. Saving keeps the map where it was (it zoomed out to the whole file).
- The fine terrain (corridor) and the canopy are fetched 25 m around the side roads too (the point cloud already
  was), so long side roads (zones) can be measured and seen; the junctions step runs before them (#20).
- GUI start: a web cache folder another window still has open is left whole instead of half deleted (that
  corrupted it, and the page could not load its own scripts: nothing responded). Each folder is moved aside in one
  step, then deleted.
- GUI step 2: the build button says what it does: Build (not built yet), Update (built, something changed since;
  the tooltip lists the steps that will run) or up to date (disabled unless Rebuild all steps is ticked). Build all
  becomes Update all and runs only the stages with something to do.
- The pointcloud step reads the whole route, under trees too (for reference: few ground points reach the ground
  there, and the centre line search still uses the intensity only where the road is open). The Point cloud view
  fills empty cells under trees from 2 m blocks, faintly.
- The centre line follows the OSM route (smoothed) and the hand-drawn stretches; the LiDAR search no longer moves
  it. Its result is kept as a suggestion (a second feature, `lidar_suggestion`, in the centre line file), and the
  terrain still gives the heights, width, crossfall and bridges along the line.
- Centre line under trees: a canopy step fetches the canopy height (IGN LiDAR HD MNH) along the route; where trees
  cover the road, the centre line search stays within 4 m of the OSM line, since the terrain there is interpolated
  from few ground points (issue #17). The centre line marks those samples (`under_trees`).
- Centre line in the open: a pointcloud step reads the LiDAR point cloud (IGN LiDAR HD COPC) near the open road only
  (HTTP ranges, 1 request per second, cached) and keeps the ground intensity in 0.5 m tiles; the search favours a
  road-wide strip darker or lighter than both sides. La Fauge SS1: 14.3 % → 2.9 % of the line more than 4 m off OSM;
  the field of issue #17 is fixed. lazrs (MIT) is a new dependency.
- Hand-drawn centre line: `[[centreline.manual]]` stretches in the stage file (points [lon, lat]) replace the
  automatic line between their ends with a smooth curve (centripetal Catmull-Rom) through the points; heights,
  width and crossfall still come from the terrain. For tight hairpins and roads under trees.
- The manifest and the stage file are written atomically (retried while Windows holds the file for a reader).
- Start rule: a `start` placemark is used where it is, with a warning when the road there is not straight, level
  and wide (the build used to move it forward, and failed when no such spot came within 1 km). Without a placemark
  the start still moves to the first plain spot. Wide now means 4.5 m (was 5 m).

### Fixed

- App step 2, Surface view: every road cell drawn, in its surface's colour (with a legend); only the first surface's
  cells were drawn since the cells were labelled by surface.
- Centre line drawn by hand: an edit right after another (two stretches sharing one vertex) was dropped, and the
  line went back on leaving the drawing.
- App wording: Build and Update make the Stage IR, not "the game files", and do not put anything "in the game" (the
  builder makes the game mod from the Stage IR). A hand-drawn centre line says it is kept in the stage file at once;
  saved pacenotes say Update puts them in the Stage IR.

## [0.1.0] - 2026-12-01

First public version. Builds drivable stages for *Assetto Corsa Rally* from open geodata and writes them as
Stage IR for [acr-extrastages](https://github.com/cherrymcgerry/acr-extrastages).

### Added

- import-route takes the surfaces from OSM when the route file has no surface placemark: the `surface` tag, else
  the road type (tracks and paths gravel, other roads tarmac). Tarmac is `TarmacSmooth`, gravel `--gravel`
  (default `GravelHard`); each change notes its reason. With surface placemarks, stretches where they and OSM
  disagree on tarmac / gravel are warned about.
- `session.py`: a route file as a session (stages, per-stage preview data, write), for the CLI and the planned
  GUI. `process/route_import.py` is split into `analyse_route` (computes, writes nothing) and the report, stage
  text and check views.
- Road surfaces: every registered ACR surface a road can be made of can be used in a stage file (16, e.g.
  `SnowSweden`, `IceLivigno`, `Concrete`, `Cobblestones`, `Sand`), not just `TarmacSmooth`, `GravelHard`,
  `GravelFine`. One table (`core/surfaces.py`) gives each surface's menu category, co-driver call and IR code;
  the importer, the CLI, the exports and the check view use it.
- Docs: which surfaces suit a road, from the game's material settings (0.7): `Concrete` is a kerb in the game
  (short stretches only), `Cobblestones` looks unfinished, the grasses and `Sand` are not a valid track.
- `import-route --all <file>`: one route file is one location, each folder one stage. Every stage is imported as
  `stages/<location>_<code>.toml`; new stage files get `[location]` from the file's document name (or
  `--location`, `--prefix`, `--country`; France is recognised from the position). Lines without placemarks
  (liaisons) are skipped. Lines with the same name in different folders (e.g. `route`) are separate stages.
- import-route is forgiving: a stretch with no OSM road is followed as drawn (`link = "line"` waypoints, also
  understood by the route step); a short run-up or end is extended along the road; one split is ignored. It stops
  only where it cannot tell what was meant. Lines that cross themselves or pass a junction twice keep their loops
  (an anchor every 200 m).
- OSM `path` and `bridleway` ways are fetched too (rallies sometimes open one); the road classes are part of the
  roads step's fingerprint. Overpass requests are retried while the server is busy.
- Check view `route.png` in the style of the docs figures: aerial imagery (IGN BD ORTHO in France) or OSM roads,
  the route coloured by surface, run-up / run-out dashed, placemarks with their distances. The views are also
  written when the import stops.
- `import-route <id> <file>`: a stage's route, timing points and surface changes from a GPX, KML, KMZ or GeoJSON
  route file. Each line is a stage (`--pick SS1`); placemarks named `<code> start / split / finish / stop` and
  `<code> TarmacSmooth / GravelHard / GravelFine` become `[timing]` and surface changes. The line is matched to OSM roads; the road
  refs and the fewest waypoints (OSM nodes) that make the route step follow it are written to the stage file,
  checked by routing them again. Check views `route.png` / `route.html` (OSM map). The line itself is never stored
  (`docs/route-import.md`).
- Stage IR: the stop zone as a `triggers[]` `VehicleBox` `EndSequenceTriggerBox` (the builder places ACR's
  `BC_EndSequenceTrigger` there), `location.surface` and `surface_mix` (menu category and mix).
- Stage files (`stages/<id>.toml`, schema v1) with a template, validation and `new` / `validate` commands.
- A fingerprinted build pipeline (`build`, `status`, `list`): terrain, roads, route, 0.5 m corridor, vista,
  centreline, package, Stage IR. Only steps whose inputs, parameters or code changed are rebuilt.
- Data providers: IGN LiDAR HD terrain (France incl. Corsica) and OpenStreetMap roads (route finding only).
- LiDAR road centreline with measured road width, planar road deck (clamped crossfall) and bridge repair.
- Road-adaptive, crack-free tiled terrain mesh; distant scenery ring.
- Stage IR export: gates with road edges, timing, collision ground by surface code, full stage and sections,
  a plain start line rule, grade audit, mixed tarmac/gravel stretches.
- Stage package and a Blender viewer with a drive-through camera.
- First stage: Muracciole – Noceta (Corsica, 16.5 km). Its 10.6 km section was driven in game via acr-extrastages.

### Changed

- Surfaces: the terrain mesh's road materials are named `road_<surface>` (`road_TarmacSmooth`, was
  `road_asphalt`). The IR codes of the first three surfaces (`TSD+`, `GD0+`, `GM0+`) are unchanged.
- Docs: the stock-stage examples for the gravels were swapped. From the game files (0.7): Wales uses `GravelHard`,
  Greece `GravelFine`; no stock stage uses `Concrete` as a road.
- New stage file format `acrmg/stage` version 1, our own and modelled on ACR's tables (`docs/stage-format.md`):
  `[location]` (menu location, country, surface category), `[stage]` (menu name), `[event]`, `[source]`,
  `[timing]` (start, two splits, finish, stop as points), route from the line start (run-up included) to the line
  end, surfaces named as ACR's materials (`TarmacSmooth`, `GravelHard`, `GravelFine`) and given as "from here on"
  points. The earlier `acr-map-generator/stage` format, modelled on rally-maps.com pages, is deprecated: such files
  are refused with a conversion table. SS8 Muracciole – Noceta is converted and builds the same route, gates and
  timing.
- Pacenotes in the Stage IR (`pacenotes.tokens`), generated from the smoothed LiDAR centreline. Calibrated against
  the stock calls of the four ACR tarmac stages, both directions (`scripts/pacenote_calibration.py`): hairpins are
  called (56 of 58, was 3), fast bends from 12° and radii up to 200 m are found (84 % of stock calls, was 66 %), grades
  within one step 89 % (was 75 %); no automatic "square".
- Docs: menu image format and layout (`docs/menu-images.md`), the acr-extrastages producer contract.
- Tool credit in every export (`sources.credit` / `sources.url` in the Stage IR, `producer.credit` / `producer.url`
  in the package), shown in the ACR location info box; README asks users to keep it.
- Docs: IGN BD ORTHO attribution in the README and `docs/licensing.md`.
