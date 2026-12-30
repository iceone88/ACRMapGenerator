<#
.SYNOPSIS
  Writes a stage spec (work/acr/specs-ir/<id>.json by default) for a Stage IR v2 folder made by another producer
  (no DR2 data, e.g. ACRMapGenerator), for mods/additive/build.ps1. Menu entries come from the IR's stage.json:

  - stage name      : `name` (resolved by acr-additive from the IR at registry time, not stored in the spec)
  - location name   : `location.name` up to the first comma ("Corsica, FR" -> "Corsica")
  - country / flag  : `location.country` (ISO 3166 code, or a country name) -> the vanilla DT_Countries row
  - surface         : `location.surface` when the IR gives one, else the longest surface in `surface_segments`
                      (asphalt / tarmac / concrete / cobblestones -> Tarmac, snow / ice -> Snow, else Gravel)
  - length          : `length_m`
  - start location  : `coordinates.start_geo` (the menu's StartLocation, fork extension)
  - difficulty      : `difficulty.level` (1-10, the menu's DifficultyLevel, fork extension; its location's is the mean of its stages')
  - menu images     : route map, track map and elevation profile drawn from the IR (elevations are absolute, ElevationOffset 0)

  The new location copies a vanilla location of the same surface (Tarmac: Alsace, Gravel: Wales, Snow: Livigno) and keeps
  its main-menu tile; the logo is a generated rally plate (scripts/menu-location-logos.ps1). Every value can be overridden.

.EXAMPLE
  pwsh -File scripts\gen-ir-spec.ps1 -Ir "$HOME\ACR Map Generator\corsica\ss8\stage_ir\corsica_muracciole_noceta_5150_15950" -Id AmgMurNoc01
#>
param(
    [Parameter(Mandatory)][string]$Ir,          # Stage IR folder (holds stage.json)
    [Parameter(Mandatory)][string]$Id,          # ACR row / package name of the stage: letters and digits, e.g. AmgMurNoc01
    [string]$OutDir = (Join-Path $(if ($env:ACRXS_WORK) { $env:ACRXS_WORK } else { Join-Path (Split-Path $PSScriptRoot) 'work' }) 'acr\specs-ir'),
    # content root of the stage's packages, /Game/<ContentRoot>/Stages/<Id>/... (default AcrXs, or $env:ACRXS_CONTENT_ROOT)
    [string]$ContentRoot = $(if ($env:ACRXS_CONTENT_ROOT) { $env:ACRXS_CONTENT_ROOT } else { 'AcrXs' }),
    [string]$LocationRow,                       # DT_TracksLocations row (default: the location name in PascalCase)
    [string]$LocationName,                      # menu text (default: location.name up to the first comma)
    [string]$Description,                       # location info box (default: "<location.name>. Built from <attribution>."; ACRMG passes its own)
    [string]$Country,                           # DT_Countries row (default: from location.country)
    [ValidateSet('Gravel', 'Tarmac', 'Snow')][string]$Surface,
    [string]$Template,                          # vanilla DT_TracksLocations row to copy (default: by surface)
    [string]$Tile,                              # vanilla DT_TracksLocationsBackgrounds row (default: -TilePng, else the template's)
    [string]$TilePng,                           # fork extension: the location's own tile, any size (default: <IR>/menu/tile.png when it exists; none: the template's), cropped to 406x737 (MenuArt.Placed)
    [double]$TileZoom = 1,                      # with a tile image: the crop made smaller by this (1 to 8; 1 = the largest crop)
    [double]$TileX = 0.5,                       # with a tile image: the crop's centre, a share of the image's width
    [double]$TileY = 0.5,                       # with a tile image: likewise, of its height
    [string]$ArtPng,                            # fork extension: the stage's own art, any size (default: <IR>/menu/art.png when it exists; none: the template's pictures): its backdrop, banner and lobby picture
    [double]$ArtZoom = 1,                       # with art: every crop made smaller by this (1 to 8)
    [double]$ArtX = 0.5,                        # with art: the crops' centre, a share of the image's width
    [double]$ArtY = 0.5,                        # with art: likewise, of its height
    [string]$Logo,                              # vanilla DT_TracksLocationsLogos row (default: a generated plate)
    [string]$LogoPng,                           # own logo image, any size (default: <IR>/menu/logo.png when it exists); fitted by scripts/location-logo-png.ps1
    [switch]$NoOwnLogo,                         # the generated plate even when the IR has an own logo (<IR>/menu/logo.png): a style picked over it
    [string]$LogoColors = '#1F3A93,#FFFFFF',    # no longer used (the generated plate's look is -LogoStyle); kept so old calls still work
    [string]$LogoStyle,                         # the generated plate's style: assets/rally-plate/banner-round-<style>.png (default: charcoal-gold); also the frame's of -LogoFrame
    [switch]$LogoFrame,                         # an own logo (-LogoPng) is put in the plate of -LogoStyle (scripts/location-logo-frame.ps1), not fitted as it is
    [switch]$LogoNoTag,                         # with -LogoFrame: without the plate's ACRMG band
    [double]$LogoZoom = 1,                      # with -LogoFrame: the image's size, 1 covering the plate (0.1 to 8; smaller shows the background)
    [double]$LogoOffsetX = 0,                   # with -LogoFrame: the image's centre moved by a share of the plate's inside (right)
    [double]$LogoOffsetY = 0,                   # with -LogoFrame: likewise (down)
    [double]$LogoRotate = 0,                    # with -LogoFrame: the image turned clockwise, in degrees
    [switch]$LogoText,                          # with -LogoFrame: "RALLY" and the location name written over the image
    [ValidateSet('white', 'black')][string]$LogoTextColour = 'white',  # with -LogoText: the text's colour
    [double]$LogoTextOffsetY = 0,               # with -LogoText: the text moved down by pixels of the 800x352 plate (up when negative)
    [string]$LogoBackground,                    # with -LogoFrame: #rrggbb behind the image's transparent parts (default: the style's plate colour)
    [switch]$NoPlates,                          # no rally plate banners on the cars (by default the location's round sticker and the door's wide banner, scripts/rally-plates.ps1)
    [switch]$PlateNoBorder,                     # the door's wide banner without its border in the style's rim colour
    [string]$PlatePng,                          # an own image on the door's wide banner (default: <IR>/menu/plate.png when it exists)
    [string]$PlateOptions,                      # how: "tag=true;style=<style>;zoom=1;x=0;y=0;rotate=0;background=#rrggbb;text=false;text_colour=white;text_y=0" (spec Location.Plate)
    [string]$SkySection,                        # config/sky.toml section (default: the sun of the IR's start, coordinates.start_geo)
    [Nullable[double]]$SkyTimeZone,             # that sun's UTC offset in force there on its date (default: the longitude's hour)
    [string]$VisualStyle,                       # config/visuals.toml [textured.<style>]: tarmac_montecarlo, tarmac_alsace, tarmac_alsace_dark, tarmac_greece, gravel_hard (Hafren), gravel_fine (Loutraki), gravel_elatia, gravel_dirt, gravel_dirt_stony, gravel_dirt_dark, gravel_dirt_red (dirt roads), gravel_smooth, gravel_smooth_light, gravel_smooth_dark, gravel_light, gravel_dark, snow_vargasen (default: gravel_fine for a mostly GravelFine gravel stage, else by surface)
    [string]$VisualStyles,                      # fork extension: a look per surface kind for a mixed road, "Gravel=gravel_elatia,Tarmac=tarmac_alsace_dark" (the spec's VisualStyles; stage-build --visuals-road-styles): each kind's stretches drawn in its style, the rest in VisualStyle's; a Stage IR whose surface_segments carry a style (a look per stretch) is drawn by those instead, these only for the stretches without one
    [string]$NativeGround,                      # fork extension: "on" or "key=value;..." (config/native-ground.toml keys; scripts/native-ground-lib.ps1): the ground in the game's own textures instead of the aerial imagery (the spec's NativeGround)
    [switch]$EdgePosts,                         # fork extension: the debug posts along the road's edges (the spec's EdgePosts; off: none, as by default)
    [switch]$Marshals,                          # fork extension, prototype: Hafren's marshals at the start and the stop zone (the spec's Marshals; off: none)
    [ValidateSet('autumn', 'summer', 'winter')]
    [string]$Crowd,                             # fork extension: living spectators, dressed for this season (the spec's Crowd)
    [switch]$ReplayCameras,                     # fork extension: the replay's TV cameras along this road (the spec's ReplayCameras; off: Hafren's, left where they are)
    [ValidateSet('Wales', 'Greece', 'Alsace', 'MonteCarlo', 'Sweden', 'Livigno')]
    [string]$Weather,                           # fork extension: the game region whose weather the stage draws from: Wales, Greece, Alsace, MonteCarlo, Sweden, Livigno (the spec's Weather; acr-additive Weather.cs; default: the template's, Wales)
    [double]$GroundOffset = 0,
    # fork extension: the service park beside the start of the road: a vanilla /Game/Levels/<Loc>ServicePark level (WalesServicePark,
    # AlsaceServicePark, GreeceServicePark, MonteCarloServicePark, SwedenServicePark), or 'none'
    # (default: the park of the road look's location, else of the surface's)
    [string]$ServicePark,
    [switch]$NoMenuImages
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'native-ground-lib.ps1')   # fork extension
if ($Id -notmatch '^[A-Za-z][A-Za-z0-9]*$') { throw "-Id must be letters and digits, starting with a letter: $Id" }
if ($ContentRoot -notmatch '^[A-Za-z][A-Za-z0-9]*$') { throw "-ContentRoot must be letters and digits, starting with a letter: $ContentRoot" }
$irDir = (Resolve-Path $Ir).Path
$stageJson = Join-Path $irDir 'stage.json'
if (-not (Test-Path $stageJson)) { throw "no stage.json in $irDir" }
$irJson = Get-Content $stageJson -Raw | ConvertFrom-Json -Depth 100
if ($irJson.schema -ne 'acrxs/stage-ir' -or [int]$irJson.version -lt 2) { throw "$stageJson is not a Stage IR v2 (schema '$($irJson.schema)', version '$($irJson.version)')" }
if (-not $irJson.name) { throw "$stageJson has no name" }

function PascalCase([string]$s) {
    $t = $s.Normalize([Text.NormalizationForm]::FormD) -replace '\p{Mn}', ''     # drop accents: Thiérache -> Thierache
    (($t -split '[^A-Za-z0-9]+' | ? { $_ } | % { $_.Substring(0, 1).ToUpperInvariant() + $_.Substring(1) }) -join '')
}

# --- location ---
$locFull = if ($irJson.location -and $irJson.location.name) { [string]$irJson.location.name } else { [string]$irJson.name }
if (-not $LocationName) { $LocationName = ($locFull -split ',')[0].Trim() }
if (-not $LocationRow) { $LocationRow = PascalCase $LocationName }
if ($LocationRow -notmatch '^[A-Za-z][A-Za-z0-9]*$') { throw "location row '$LocationRow' must be letters and digits (use -LocationRow)" }

# --- country: DT_Countries rows are English names in PascalCase with odd casing (FinlAnd, PolAnd), so match case-insensitively ---
$countryRows = @(
    'Afghanistan', 'Albania', 'Algeria', 'Andorra', 'Angola', 'AntiguaAndBarbuda', 'Argentina', 'Armenia', 'Australia', 'Austria',
    'Azerbaijan', 'Bahamas', 'Bahrain', 'Bangladesh', 'Barbados', 'Belarus', 'Belgium', 'Belize', 'Benin', 'Bolivia',
    'BosniaAndHerzegovina', 'Botswana', 'Brazil', 'Brunei', 'Bulgaria', 'Burkinafaso', 'Burundi', 'CaboVerde', 'Cambodia', 'Cameroon',
    'Canada', 'CentralAfricanRepublic', 'Chad', 'Chile', 'China', 'Colombia', 'Comoros', 'RepublicOfTheCongo', 'Costarica', 'Croatia',
    'Cuba', 'Cyprus', 'CzechRepublic', 'DemocraticRepublicOfTheCongo', 'Denmark', 'Djibouti', 'Dominica', 'DominicanRepublic', 'Ecuador',
    'Egypt', 'Elsalvador', 'EquatorialGuinea', 'Eritrea', 'Estonia', 'Eswatini', 'Ethiopia', 'Fiji', 'FinlAnd', 'France', 'Gabon',
    'Gambia', 'Georgia', 'Germany', 'Ghana', 'Greece', 'Grenada', 'Guatemala', 'Guinea', 'GuineaBissau', 'Guyana', 'Haiti', 'Honduras',
    'HongKong', 'Hungary', 'IcelAnd', 'India', 'Indonesia', 'Iran', 'Iraq', 'IrelAnd', 'Israel', 'Italy', 'CoteDivoire', 'Jamaica',
    'Japan', 'Jordan', 'Kazakhstan', 'Kenya', 'Kiribati', 'Kuwait', 'Kyrgyzstan', 'Laos', 'Latvia', 'Lebanon', 'Lesotho', 'Liberia',
    'Libya', 'Liechtenstein', 'Lithuania', 'Luxembourg', 'Macau', 'Madagascar', 'Malawi', 'Malaysia', 'Maldives', 'Mali', 'Malta',
    'Mauritania', 'Mauritius', 'Mexico', 'Micronesia', 'Moldova', 'Monaco', 'Mongolia', 'Montenegro', 'Morocco', 'Mozambique', 'Myanmar',
    'Namibia', 'Nauru', 'Nepal', 'Netherlands', 'NewZealand', 'Nicaragua', 'Niger', 'Nigeria', 'NorthKorea', 'NorthMacedonia', 'Norway',
    'Oman', 'Pakistan', 'Palau', 'Panama', 'PapuaNewGuinea', 'Paraguay', 'Peru', 'Philippines', 'PolAnd', 'Portugal', 'Qatar', 'Romania',
    'Russia', 'Rwanda', 'SaintKittsAndNevis', 'SaintLucia', 'SaintVincentAndThegrenadines', 'Samoa', 'Sanmarino', 'SaotomeAndPrincipe',
    'SaudiArabia', 'Senegal', 'Serbia', 'Seychelles', 'SierraLeone', 'Singapore', 'Slovakia', 'Slovenia', 'SolomonIslands', 'Somalia',
    'SouthAfrica', 'SouthKorea', 'SouthSudan', 'Spain', 'Srilanka', 'Sudan', 'Suriname', 'Sweden', 'Switzerland', 'Syria', 'Taiwan',
    'Tajikistan', 'Tanzania', 'ThailAnd', 'EastTimor', 'Togo', 'Tonga', 'TrinidadAndTobago', 'Tunisia', 'Turkey', 'Turkmenistan', 'Tuvalu',
    'Uganda', 'Ukraine', 'UnitedArabemirates', 'UnitedKingdom', 'UnitedStates', 'Uruguay', 'Uzbekistan', 'Vanuatu', 'Vaticancity',
    'Venezuela', 'Vietnam', 'Wales', 'Yemen', 'Zambia', 'Zimbabwe'
)   # DT_Countries of ACR build 25170642 (minus "Other")
# ISO codes whose .NET English name differs from the row
$isoRow = @{ CZ = 'CzechRepublic'; KR = 'SouthKorea'; KP = 'NorthKorea'; CG = 'RepublicOfTheCongo'; CD = 'DemocraticRepublicOfTheCongo'
    CI = 'CoteDivoire'; TL = 'EastTimor'; VA = 'Vaticancity'; MK = 'NorthMacedonia'; SZ = 'Eswatini'; CV = 'CaboVerde'; MO = 'Macau'
    HK = 'HongKong'; MM = 'Myanmar'; TR = 'Turkey'; RU = 'Russia'; FM = 'Micronesia'; ST = 'SaotomeAndPrincipe'; BN = 'Brunei'; LA = 'Laos'
    SY = 'Syria'; IR = 'Iran'; TZ = 'Tanzania'; MD = 'Moldova'; BO = 'Bolivia'; VE = 'Venezuela'; VN = 'Vietnam'; GB = 'UnitedKingdom'; UK = 'UnitedKingdom' }
function Find-CountryRow([string]$code) {
    if (-not $code) { return $null }
    $c = $code.Trim()
    if ($c.Length -eq 2 -and $isoRow.ContainsKey($c.ToUpperInvariant())) { return $isoRow[$c.ToUpperInvariant()] }
    $names = @($c)
    if ($c.Length -eq 2) { try { $names = @(([Globalization.RegionInfo]::new($c)).EnglishName) + $names } catch { } }
    foreach ($n in $names) {
        $key = (PascalCase ($n -replace '&', ' and ')).ToLowerInvariant()
        $hit = $countryRows | ? { $_.ToLowerInvariant() -eq $key } | Select-Object -First 1
        if ($hit) { return $hit }
    }
    return $null
}
if (-not $Country) {
    $Country = Find-CountryRow $irJson.location.country
    if (-not $Country) { Write-Warning "no DT_Countries row for location.country '$($irJson.location.country)'; keeping the template's flag (use -Country)" }
}
elseif ($Country -notin $countryRows) {
    $row = Find-CountryRow $Country
    if (-not $row) { throw "-Country '$Country' is not a DT_Countries row" }
    $Country = $row
}

# --- surface: the IR's location.surface (Gravel / Tarmac / Snow) when it gives one, else the longest surface ---
if (-not $Surface -and $irJson.location.surface -in @('Gravel', 'Tarmac', 'Snow')) { $Surface = [string]$irJson.location.surface }
if (-not $Surface) {
    $len = @{}
    foreach ($seg in @($irJson.surface_segments)) {
        if (-not $seg) { continue }
        $k = switch -Regex ([string]$seg.surface) { 'asphalt|tarmac|concrete|cobble|paved' { 'Tarmac' } 'snow|ice' { 'Snow' } default { 'Gravel' } }
        $len[$k] = [double]$len[$k] + ([double]$seg.to - [double]$seg.from)
    }
    $Surface = if ($len.Count) { ($len.GetEnumerator() | Sort-Object Value -Descending | Select-Object -First 1).Key } else { 'Gravel' }
}
if (-not $Template) { $Template = @{ Tarmac = 'Alsace'; Gravel = 'Wales'; Snow = 'Livigno' }[$Surface] }

# --- road look: the Greek stages' gravel road for a gravel stage that is mostly GravelFine (their gravel; GravelHard is Wales') ---
if (-not $VisualStyle -and $Surface -eq 'Gravel') {
    $gravel = @{}
    foreach ($seg in @($irJson.surface_segments)) {
        if ($seg -and [string]$seg.surface -match '^Gravel') { $gravel[[string]$seg.surface] = [double]$gravel[[string]$seg.surface] + ([double]$seg.to - [double]$seg.from) }
    }
    $main = if ($gravel.Count) { ($gravel.GetEnumerator() | Sort-Object Value -Descending | Select-Object -First 1).Key }
    if ($main -eq 'GravelFine') { $VisualStyle = 'gravel_fine' }
}

# --- service park (fork extension): the one of the location whose road the stage is drawn with ---
if (-not $ServicePark) {
    $ServicePark = switch -Regex ($VisualStyle) {
        '^tarmac_montecarlo$' { 'MonteCarloServicePark' }
        '^tarmac_alsace' { 'AlsaceServicePark' }
        '^(tarmac_greece|gravel_fine|gravel_elatia)$' { 'GreeceServicePark' }
        '^gravel_hard$' { 'WalesServicePark' }
        '^snow_' { 'SwedenServicePark' }
        default { @{ Tarmac = 'MonteCarloServicePark'; Gravel = 'WalesServicePark'; Snow = 'SwedenServicePark' }[$Surface] }
    }
}
if ($ServicePark -ne 'none' -and $ServicePark -notmatch '^[A-Za-z]+ServicePark$') { throw "-ServicePark must be a <Location>ServicePark level or none: $ServicePark" }

if (-not $Description) {
    $attr = @($irJson.sources.attribution | ? { $_ })
    $Description = if ($attr) { "$locFull. Built from $($attr -join ', ')." } else { "$locFull." }
    $credit = [string]$irJson.sources.credit
    if ($credit) { $Description += " $($credit.TrimEnd('.'))." }
}

$km = [math]::Round([double]$irJson.length_m / 1000, 3)
$loc = [ordered]@{ Row = $LocationRow; Template = $Template; Name = $LocationName; Description = $Description }
if ($Tile) { $loc.Tile = $Tile }
else {
    # fork extension (#457): the location's own tile, placed as the app shows it
    if (-not $TilePng -and (Test-Path (Join-Path $irDir 'menu\tile.png'))) { $TilePng = Join-Path $irDir 'menu\tile.png' }
    if ($TilePng -and $TilePng -ne 'none') {
        $loc.TilePng = (Resolve-Path $TilePng).Path
        if ($TileZoom -ne 1) { $loc.TileZoom = $TileZoom }
        if ($TileX -ne 0.5) { $loc.TileX = $TileX }
        if ($TileY -ne 0.5) { $loc.TileY = $TileY }
    }
}
if (-not $LogoPng -and -not $NoOwnLogo -and (Test-Path (Join-Path $irDir 'menu\logo.png'))) { $LogoPng = Join-Path $irDir 'menu\logo.png' }
if ($Logo) { $loc.Logo = $Logo }
else {
    if ($LogoStyle -and -not (Test-Path (Join-Path $PSScriptRoot "..\assets\rally-plate\banner-round-$LogoStyle.png"))) { throw "-LogoStyle ${LogoStyle}: no assets/rally-plate/banner-round-$LogoStyle.png" }
    if ($LogoPng) {
        $loc.LogoPng = (Resolve-Path $LogoPng).Path
        if ($LogoFrame) {
            $loc.LogoFrame = $true; $loc.LogoTag = -not $LogoNoTag
            if ($LogoZoom -ne 1) { $loc.LogoZoom = $LogoZoom }
            if ($LogoOffsetX -ne 0) { $loc.LogoOffsetX = $LogoOffsetX }
            if ($LogoOffsetY -ne 0) { $loc.LogoOffsetY = $LogoOffsetY }
            if ($LogoRotate -ne 0) { $loc.LogoRotate = $LogoRotate }
            if ($LogoText) {
                $loc.LogoText = $true; $loc.LogoTextColour = $LogoTextColour
                if ($LogoTextOffsetY -ne 0) { $loc.LogoTextOffsetY = $LogoTextOffsetY }
            }
            if ($LogoBackground) {
                if ($LogoBackground -notmatch '^#[0-9a-fA-F]{6}$') { throw "-LogoBackground ${LogoBackground}: #rrggbb" }
                $loc.LogoBackground = $LogoBackground
            }
            if ($LogoStyle) { $loc.LogoStyle = $LogoStyle }
        }
    }
    else {
        $loc.GenLogo = $true; $loc.LogoColors = $LogoColors
        if ($LogoStyle) { $loc.LogoStyle = $LogoStyle }
    }
}
# an own image's options, "key=value;..." -> the spec's object (scripts/rally-plates.ps1)
function PlateImage([string]$png, [string]$options, [string]$what) {
    $o = [ordered]@{ Png = (Resolve-Path $png).Path }
    $names = @{ tag = 'Tag'; style = 'Style'; zoom = 'Zoom'; x = 'OffsetX'; y = 'OffsetY'; rotate = 'Rotate'
        background = 'Background'; text = 'Text'; text_colour = 'TextColour'; text_y = 'TextOffsetY' }
    foreach ($kv in @($options -split ';' | ? { $_.Trim() })) {
        $k, $v = $kv -split '=', 2
        $k = $k.Trim(); $v = "$v".Trim()
        if (-not $names.ContainsKey($k)) { throw "-${what}Options: unknown key '$k' (one of $($names.Keys -join ', '))" }
        $o[$names[$k]] = switch ($k) {
            { $_ -in 'tag', 'text' } { $v -eq 'true' }
            { $_ -in 'zoom', 'x', 'y', 'rotate', 'text_y' } { [double]::Parse($v, [Globalization.CultureInfo]::InvariantCulture) }
            'style' { if (-not (Test-Path (Join-Path $PSScriptRoot "..\assets\rally-plate\banner-round-$v.png"))) { throw "-${what}Options style ${v}: no such style" }; $v }
            'background' { if ($v -notmatch '^#[0-9a-fA-F]{6}$') { throw "-${what}Options background ${v}: #rrggbb" }; $v }
            'text_colour' { if ($v -notin 'white', 'black') { throw "-${what}Options text_colour ${v}: white or black" }; $v }
        }
    }
    $o
}
if (-not $NoPlates) {
    $loc.Plates = $true
    if ($PlateNoBorder) { $loc.PlateBorder = $false }
    if (-not $PlatePng -and (Test-Path (Join-Path $irDir 'menu\plate.png'))) { $PlatePng = Join-Path $irDir 'menu\plate.png' }
    if ($PlatePng) { $loc.Plate = PlateImage $PlatePng $PlateOptions 'Plate' }
    if (-not $Logo -and $LogoStyle -and -not $loc.LogoStyle) { $loc.LogoStyle = $LogoStyle }   # the plates follow the style
}
if ($Country) { $loc.Country = $Country }
$loc.Surface = $Surface

# fork extension: the IR's variants (a shorter one, the other direction), rows of their own under the same track, each with
# its own data layers (below; tools/acr-ref/Variants.cs)
$variants = @([ordered]@{ Row = "${Id}FullForward"; Template = 'WelesS4HafrenSouthFullForward'; Length = $km })
$irOf = @{ '' = $irJson }   # each row's Stage IR, by its variant's name ('' the full stage)
if (@($irJson.variants | ? { $_ }).Count) {
    foreach ($v in $irJson.variants) {
        $row = [ordered]@{
            Row = "${Id}_$($v.name)"; Template = "WelesS4HafrenSouthFull$(if ($v.reverse) { 'Reverse' } else { 'Forward' })"
            Length = [math]::Round([double]$v.length_m / 1000, 3); Ir = $v.name
        }
        $irOf[$v.name] = Get-Content (Join-Path $irDir $v.file) -Raw -Encoding utf8 | ConvertFrom-Json
        $geo = $irOf[$v.name].coordinates.start_geo   # its own start
        if ($geo) { $row.Start = [ordered]@{ Latitude = [double]$geo.lat; Longitude = [double]$geo.lon } }
        $variants += $row
    }
}

$spec = [ordered]@{
    Id       = $Id
    IrDir    = $irDir
    Level    = "/Game/$ContentRoot/Stages/$Id/$Id"
    Location = $loc
    # Track.Name / Variants[].Name / StageName: left empty, acr-additive reads them from the IR's `name`
    Track    = [ordered]@{ Template = 'WalesS4HafrenSouth' }
    Variants = $variants
    Clone    = [ordered]@{
        Packages = [ordered]@{
            '/Game/Levels/WalesS4HafrenSouth' = "/Game/$ContentRoot/Stages/$Id/$Id"
            '/Game/Environments/WalesS4HafrenSouth/DataAssets/DA_WalesS4HafrenSouthBakedData' = "/Game/$ContentRoot/Stages/$Id/DA_${Id}BakedData"
            '/Game/Data/Pacenote/Tables/DT_PacenoteHafrenSouthForward' = "/Game/$ContentRoot/Stages/$Id/DT_Pacenote${Id}Forward"
        }
        Objects  = [ordered]@{
            'WalesS4HafrenSouth' = $Id
            'DA_WalesS4HafrenSouthBakedData' = "DA_${Id}BakedData"
            'DT_PacenoteHafrenSouthForward' = "DT_Pacenote${Id}Forward"
        }
    }
}
# fork extension: the own data layers of the stage and of each variant, two each as the game's variants have (acr-ref
# DataLayers.cs, docs/ir-stages.md): copies of Hafren's forward gameplay layer asset below the stage's level, new instances
# in its WorldDataLayers. stage-build puts that one's gameplay cell and its marshals' cells in the GameplayActors one (its
# Drive: "full" or the variant's name); RallyProps is empty for now. Each row loads its own through new DT_DataLayers rows
$layerDir = "/Game/$ContentRoot/Stages/$Id/$Id"
$spec.OwnLayers = @()
$spec.DataLayers = @()
foreach ($row in $variants) {
    $sfx = if ($row.Ir) { "_$($row.Ir)" } else { '' }
    $spec.OwnLayers += [ordered]@{ Asset = "DL_${Id}${sfx}GameplayActors"; Drive = $(if ($row.Ir) { $row.Ir } else { 'full' }) }
    $spec.OwnLayers += [ordered]@{ Asset = "DL_${Id}${sfx}RallyProps"; Cells = @() }
    $spec.DataLayers += @(foreach ($kind in 'RallyProps', 'GameplayActors') {
        [ordered]@{ Row = "${Id}${sfx}$kind"; Asset = "$layerDir/DL_${Id}${sfx}$kind.DL_${Id}${sfx}$kind" }
    })
    $row.DataLayers = @("${Id}${sfx}RallyProps", "${Id}${sfx}GameplayActors")   # the game's order: RallyProps, GameplayActors
}
# the menu's start location (fork extension, MenuInfo.cs): the IR's start_geo, at the timing start
if ($irJson.coordinates.start_geo) {
    $spec.Variants[0].Start = [ordered]@{ Latitude = [double]$irJson.coordinates.start_geo.lat; Longitude = [double]$irJson.coordinates.start_geo.lon }
}
foreach ($row in $spec.Variants) {
    $d = $irOf[$(if ($row.Ir) { $row.Ir } else { '' })].difficulty   # each row's own (a variant's from its file)
    # the menu's difficulty (fork extension, MenuDifficulty.cs): the IR's estimate from its pacenotes; without one, Hafren's 7
    if ($d -and $null -ne $d.level) {
        $level = [int]$d.level
        if ($level -lt 1 -or $level -gt 10) { throw "difficulty.level must be 1-10: $level" }
        $row.DifficultyLevel = $level
    }
    # the menu's road width (fork extension, MenuRoadWidth.cs): the IR's median width of the timed gates, to 0.1 m as the game
    # shows it; without one, Hafren's 4.5
    if ($d -and $null -ne $d.width_m) {
        $width = [math]::Round([double]$d.width_m, 1)
        if ($width -le 0 -or $width -gt 50) { throw "difficulty.width_m must be 0-50 m: $width" }
        $row.RoadWidth = $width
    }
}
if ($SkySection) { $spec.SkySection = $SkySection }
elseif ($irJson.coordinates.start_geo) {
    # the sun of the stage's own place, as config/sky.toml's fields: a local summer afternoon. The time zone: the legal
    # one when given (ACRMG passes it), so the game's fixed 15:59 is four in the afternoon by the local clock; else the
    # longitude's hour (about four by the sun).
    $lat = [double]$irJson.coordinates.start_geo.lat
    $lon = [double]$irJson.coordinates.start_geo.lon
    $spec.Sky = [ordered]@{
        Latitude = $lat; Longitude = $lon; TimeZone = $(if ($null -ne $SkyTimeZone) { [double]$SkyTimeZone } else { [int][math]::Round($lon / 15) })
        Year = 2025; Month = $(if ($lat -lt 0) { 1 } else { 7 }); Day = 15
    }
}
if ($VisualStyle) { $spec.VisualStyle = $VisualStyle }
if ($VisualStyles) { $spec.VisualStyles = $VisualStyles }   # fork extension
if ($NativeGround) { $spec.NativeGround = ConvertTo-NativeGroundSpec $NativeGround }   # fork extension
if ($Weather) { $spec.Weather = $Weather }   # fork extension
$spec.EdgePosts = [bool]$EdgePosts   # fork extension: always written, so a spec from before it is told apart (ACRMG's install status)
if ($Marshals) { $spec.Marshals = $true }   # fork extension
if ($Crowd) { $spec.Crowd = $Crowd }   # fork extension
if ($ReplayCameras) { $spec.ReplayCameras = $true }   # fork extension
if ($GroundOffset -ne 0) { $spec.GroundOffset = $GroundOffset }
if ($ServicePark -ne 'none') { $spec.ServicePark = $ServicePark }
# IR elevations are absolute (metres above sea level), so the menu's min / max / start elevation need no offset
if (-not $NoMenuImages) {
    $spec.Menu = [ordered]@{ Images = $true; ElevationOffset = 0 }
    # fork extension (#457): the stage's own art for its backdrop, banner and lobby picture, placed as the app shows it
    if (-not $ArtPng -and (Test-Path (Join-Path $irDir 'menu\art.png'))) { $ArtPng = Join-Path $irDir 'menu\art.png' }
    if ($ArtPng -and $ArtPng -ne 'none') {
        $spec.Menu.ArtPng = (Resolve-Path $ArtPng).Path
        if ($ArtZoom -ne 1) { $spec.Menu.ArtZoom = $ArtZoom }
        if ($ArtX -ne 0.5) { $spec.Menu.ArtX = $ArtX }
        if ($ArtY -ne 0.5) { $spec.Menu.ArtY = $ArtY }
    }
}

New-Item -ItemType Directory -Force $OutDir | Out-Null
$out = Join-Path $OutDir "$($Id.ToLowerInvariant()).json"
Set-Content -Path $out -Value ($spec | ConvertTo-Json -Depth 8) -Encoding utf8
Write-Host "wrote $out"
Write-Host ("  {0} | {1} ({2}, {3}, flag {4}) | {5} km" -f $irJson.name, $LocationName, $LocationRow, $Surface, $(if ($Country) { $Country } else { "template's" }), $km)
