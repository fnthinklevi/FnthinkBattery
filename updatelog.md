# Update log

All notable changes to FnthinkBattery since 1.0.0 are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project follows [Semantic Versioning](https://semver.org/).
Earlier entries, from before the FnthinkBattery naming, stay in CHANGELOG.md.

## [Unreleased]

### Fixed

- Advanced no longer expands the supported-device list automatically, and the
  provider cards are built only when that disclosure is opened. Opening the
  page stays light even with the full provider catalogue installed.
- Rapidly clicking Settings navigation no longer leaves two pages stacked or
  shows the previous page under the newly selected tab. An interrupted slide is
  now settled before the next page opens, a solid page layer hides the old tab
  during the slide, and bursts of clicks switch without replaying a partial
  animation.
- The Settings close button hides the window before saving and tearing down the
  Tk widget tree, so a fully built window no longer appears to hang for a second
  or two after the click.

## [1.2.0] - 2026-12-06

### Changed

- Settings has a neutral desktop layout: a compact search field and app profile
  in the rail, colourful icon navigation with a quiet selected row, a centred
  page title with a single close button, and grouped neutral cards with coloured
  glyphs, hairline row separators, blue switches and right-aligned values. The
  old green settings accent is gone; controls use the same blue accent and
  rounded corners.
- Settings has an Interface size choice in General: follow the system scale, or
  pick 90 %, 110 %, 125 % or 150 %. The default follows the desktop's native
  resolution and Windows DPI scale once instead of deriving density from the
  already scaled window width, and the window only grows when a larger step
  would otherwise clip the rail or a row.
- Battery reads now default to every five minutes instead of every minute, and
  stay selectable from 15 seconds to 5 minutes. Longer intervals mean fewer HID
  queries and less chance of disturbing a device. Profiles still on the old
  one-minute default move once; a later explicit choice is kept.
- The About page is now an app card with a Windows badge, full-width support
  cards with clear actions, and a matching licenses row.
- Navigation filters live as you type in the search field; page changes,
  navigation hover, switches and buttons animate, while dropdowns are drawn in
  the app palette instead of the native white Windows menu.
- The icon catalogue, provider expander, device naming field and preview cards
  use the same card surface and spacing as the rest of Settings.
- Opening Settings now closes the tray flyout and device dashboard first, so
  their always-on-top layers cannot sit over the settings window.
- Settings follows the Windows animation preference and high-contrast mode: when
  animations are off, pages and controls change immediately.

### Fixed

- Settings rounded cards, icon tiles, switches, buttons, avatars and symbol
  glyphs are drawn with supersampled bitmaps, so high-DPI edges and corners no
  longer show stair-step aliasing.
- Settings page changes no longer flash the content area: the outgoing page
  stays visible while the incoming page is laid out, and pages are no longer
  switched from `place` to `pack` at the end of the slide.
- The taskbar strip appears at once when the app starts even if a maximized app
  such as Xshell 8 has focus. Windows reports that state as full-screen
  (QUNS_BUSY) although the taskbar is visible; the strip now requires the
  foreground window to cover the whole taskbar before staying hidden instead
  of falling back to notification-area icons.
- The packaged app bundles the runtime DLLs used by ctypes and Tcl/Tk, so
  Settings opens from the installed build instead of failing at startup.

## [1.1.1] - 2026-12-05

### Added

- The installer now asks for its language before the welcome page. The language
  dialog offers every language the app supports, and the choice also applies to
  the uninstaller.

### Fixed

- Opening Settings no longer crashes when a Windows device name contains an
  unpaired UTF-16 surrogate. The settings transport replaces the malformed
  character with U+FFFD before it crosses the JSON Lines pipe.
- Settings text is always decoded as UTF-8 in the windowed build, so localized
  labels no longer appear as mojibake on systems with an ANSI code page.

## [1.1.0] - 2026-12-05

### Added

- Devices can import a local SVG, PNG or ICO as a device icon. The file is
  validated and normalised to the same 1024 px tray master as the Iconify
  catalogue, stored in the data directory, and restored offline.

### Changed

- The bundled Iconify catalogue is curated: 24 collections with 99,843 names
  instead of 207 collections with 400,056 names. Decorative and duplicate
  families (the `withicons` themes, the `streamline` variants and similar) were
  removed, cutting about 11.9 MB of manifests from the installer. The pinned
  review for the full catalogue stays in `fnthink/iconify_data/audit_sources.json`.
- The installer no longer carries Pillow's AVIF decoder. The app reads PNG, ICO
  and JPEG artwork only, and the plugin is 7.5 MB unpacked, about 1.8 MB in the
  installer. Opening an AVIF file now reports an unknown format instead of
  decoding it.
- Settings now run in a tkinter window inside `FnthinkBattery.exe --settings`
  instead of a separate C# WinUI companion. The .NET SDK, Windows App SDK
  publish tree, NuGet/AOT toolchain and native settings symbols are gone from
  the build, and the installer no longer looks for a second executable. Pages,
  colour themes, keyboard navigation, high-contrast colours and the icon browser
  keep the existing JSON Lines protocol.

## [1.0.1] - 2026-11-29

### Added

- Taskbar strip left of the notification area: one segment per device with its
  pictogram and percentage. Left-clicking the strip opens the card popup
  ("Peripheral battery") with one card per device, a device page link, Settings,
  Refresh now and last-refresh information; right-clicking keeps the per-device
  menu. The strip follows taskbar theme, DPI and horizontal position, and falls
  back to notification-area icons when the shell is not available.
- The strip is drawn with per-pixel alpha (no colour key), so glyphs keep clean
  edges over a translucent taskbar. Each device always keeps its pictogram. The
  strip is never wider than two devices with pictogram and percentage: a third
  device switches the strip to pictograms only at that same width, and when the
  taskbar leaves less room the device that needs attention keeps its percentage
  while the others drop to their pictogram. On a bar with only a few pixels to
  spare it goes compact (tighter padding, "54" instead of "54%"). Its text colour
  follows the bar's actual brightness, not the Windows theme.
- The strip measures the picture of the bar to find the empty gap beside the
  notification glyphs, and never draws over a task button or a notification icon:
  a bar that leaves no gap falls back to the notification-area icons instead.
- Display location is switchable in Settings > Icons: notification-area icons or
  the taskbar strip. In notification-area mode, a second option shares one icon
  for every device. Both changes apply without restarting the app.
- A strip that found no room falls back to the notification-area icons and asks
  for its place again on a slow backoff (45 s doubling to 5 min), so it returns
  by itself once a crowded taskbar has room again.
- The app keeps its own notification-area icon while the strip is the view, so a
  running app can always be reached and quit from the tray even when no device
  icon is shown.
- The card popup answers its Settings and Refresh buttons in the footer:
  "Refreshing..." until the poll finishes (or a plain "no answer" note), and
  "Opening Settings..." while the settings window starts.
- A card keeps the width it has beside another card, so a single device no
  longer stretches across the whole popup when the other devices disconnect.

### Fixed

- The strip hides while a full-screen application owns the screen, as the
  notification area does, so it no longer floats over a game or a presentation;
  it returns when that app closes.
- The strip no longer gives up its place when the empty gap beside the
  notification area is only a few pixels short of the layout it picked: the
  layout is now chosen for the width that is actually placeable (the gap minus
  the tray margin), so two devices stay on the bar instead of falling back to
  tray icons. A strip that does come back also hides the tray icons before it
  measures the gap, not after. And a moment when every device is asleep or
  offline keeps the strip (as the dim Bluetooth mark) instead of being read as
  "no room" and handing the view back to the tray icons. A device icon that has
  just been registered squeezes the run for a moment; the strip now takes a
  second look 0.6 s later before it falls back, so that moment no longer costs
  it its place.

### Changed

- The space between a device's pictogram and its number, and between two
  devices, is tighter, so both devices keep their percentage in a run that used
  to drop one of them.
- Each device now keeps a registered notification-area icon even when a shared
  icon or the taskbar strip hides it, so low-battery notifications, menus and
  live display switching keep working.
- Release notes and the preview What's new read `updatelog.md`; `CHANGELOG.md`
  stays a local file and is no longer shipped.

## [1.0.0] - 2026-11-27

### Added

- Pulsar mice on the shared 8K Dongle Gen.2 (`3710:5406`) are named by the model the
  mouse reports (X2N, X2H, X3, Xlite CrazyLight and the other XS-1 generation shapes)
  instead of always "X2 CrazyLight Mini". Adds the X2N CrazyLight cable id `3710:3510`.
- ASUS TUF Gaming H3 Wireless headset (`0B05:1963`): battery level from the voltage the
  headset reports, in Armoury Crate's 25 % steps, using the read request captured from
  Armoury Crate, and charging on the USB-C cable.
- Akko Verge S9 Ultra (`36EB:1087` dongle, `36EB:0087` USB cable): read the level from the
  dongle's HID report 2 (`02 10` link, `02 12` battery), decoded from a USBPcap capture of
  the vendor app, with the frame's two-byte trailer computed and the reply's trailer
  checked. The dongle exchange has no charging flag. Charging comes from the wired id
  (`36EB:0087`), which the vendor app shows as a *Charging* card: its presence is the
  charging signal and the level stays the dongle's last reading. Confirmed by the reporter
  of #505: the level and the cable
  charging state both work.

- VXE R1 Pro Max on its cable as `373B:1273` (some units use ATK's vendor id on the
  cable): the level and charging are read as on `3554:F58C`. On either cable id the
  mouse keeps its receiver's icon, which turns to charging and back, instead of a
  second icon that stayed for a poll interval after each plug or unplug; a name,
  hidden choice or history saved under the old cable key moves to it.

### Changed

- Refresh the project README with theme-aware previews and a Russian translation.
- Prepare a separate production signing chain for application executables,
  Inno's embedded 64-bit helper, uninstallers and temporary setup copies, and the outer installer.
  Production signing activation follows certificate issuance and verification
  of trusted timestamped signatures and installer checks.
- Recognize the pinned self-signed TEST certificate's untrusted-root result on
  Windows without trusting the certificate or accepting other signature errors.
- Make tray device names bold with smaller status details and fit menu widths to
  their content. Double-click the highlighted name to rename it in place; Enter
  saves and Escape cancels. Add a This device submenu for hiding, low-battery
  alerts and device settings. Use a system tooltip above the name, balanced
  name-highlight padding and a rounded rename field. Fit device-action and
  alert-threshold submenus to their contents. Keep nested selections behind
  overlapping submenus, close abandoned submenus after a short hover delay,
  and smooth highlight edges and the rename hint's appearance. Returning to a
  parent opener dismisses deeper menu levels; all alert menus share the same
  threshold choices. Keep highlight moves in their existing layer and apply
  structural window ordering together to avoid flicker in overlapping submenus.
- Label the MSI provider as wireless devices in Portuguese, including keyboards.
- Reduce the memory peak when Settings prepares Iconify search: build the name
  index in one buffer without filling the browsing fingerprint cache.
- Read the verified registry and icon manifests in small bounded chunks,
  avoiding large temporary buffers while retaining size and integrity checks.
- Use UTF-8 on both sides of the Iconify worker pipes so non-ASCII author names,
  searches and profile paths load correctly on Windows with legacy code pages.
- Send selected-icon changes as bounded deltas instead of repeating the full
  list on every browse request; report corrupt registry streams consistently.
- Reuse verified selected icon masters when reopening the catalog, and release
  closed Settings sessions without waiting for cyclic garbage collection.
- Browse and render Iconify candidates in a disposable process, releasing its
  search indexes and rendering memory when Settings closes. Keep only selected
  tray artwork in the app, and discard closed Settings preview frames.

- Restrict battery requests to sourced HID control collections, keep confirmed
  cable routes, hold unsourced receiver paths, and restore Barracuda receiver
  mode after failed reads. Correct
  URX and MCHOSE K87 request framing; identify Azoth 96 HE on its shared receiver.
  Barracuda `1532:0550` automatic writes are held pending a sourced capture;
  the owner-confirmed whole-build level does not identify its battery exchange.

- Identify supported Sony USB controllers by their own pairing address so one
  controller keeps its identity across USB ports and Bluetooth. Keep ambiguous
  or anonymous controllers separate instead of transferring another pad's settings.
- Refuse invalid controller battery states and capacities; report Sony battery
  faults without repeatedly treating the controller as newly connected. Avoid
  assigning Windows battery reports to multiple XInput pads by list order.
- Identify the next pre-release as 1.18.0 and allow its updater to install the
  stable 1.18.0 when available. Preview What's new uses the bundled changelog.
- Refuse malformed Attack Shark R5 battery replies instead of turning an invalid
  percentage into 0%. Keep the X820 keyboard's unsupported charging state unknown.
- Keep custom icon artwork compressed in memory: about 20-60 KB per icon instead of
  1 MB (single colour) or 4-8 MB (colour) of raw pixels.
- Custom Iconify tray icons no longer load the whole icon-library registry at start-up
  (about 4 MB, with a 12 MB peak while reading it); it is read when Settings browses
  icons or an older selection has to be checked.
- Start the tray menu's window system when the menu (or another window) first opens,
  not at start-up: about 4 MB less for sessions that never open the menu, at the
  cost of about 70 ms on the first open.
- Use less memory while running: the app no longer keeps its full-size (1024 px)
  icon artwork in memory after drawing the small icons it needs (about 4 MB), and
  saving a tray icon no longer loads every Pillow image plugin (about 1.3 MB).

- Wait briefly for GitHub release-attestation availability before completing
  pre-release verification.

- Publish selected pre-release builds manually, with matching source tags and
  immutable assets, instead of replacing one rolling release. Automatic merge
  builds remain available as Actions artifacts.

- Read Bluetooth devices inside the app instead of in a background PowerShell
  process, which used about 80 MB of memory on its own (#509). Same devices,
  levels and connect/disconnect timing; PowerShell stays the fallback if the
  in-app read fails.
- Keep a Bluetooth phone's icon and last level live through Windows connection
  flaps of up to 30 seconds instead of greying and removing it for a doze.
  Expiry greys only that phone once; later missing snapshots remove it without
  restarting the grace or changing other devices' disconnect counters.
- Rename the Settings > About "Project page" link to "GitHub page", and move the
  interface font and Lucide credits from their own card into Authors and
  licenses.
- Smoothly animate the Settings charge-ring preview when switching devices.
- Align Settings and What’s new branding with the approved logo spacing and alignment.

- URX Core75 now checks the product string as well as `36B0:3002`, so an
  EVO75 on the same receiver id is no longer labelled as a URX board (#448).
- Keep the TEST signing credential in the protected signing jobs only; build
  and packaging jobs do not receive or forward it.

- Add isolated, opt-in test signing for application and installer builds.
- MCHOSE V9 no longer retries a refused output report as a feature report;
  Atlas Air no longer falls back to an unverified CoAP tunnel. Affected devices
  can show no reading until that connection's protocol is verified. Malformed
  battery values are refused rather than clamped to a plausible percentage.
- Match What's new branding to Settings, with Outfit lettering, closer icon
  spacing and a brighter accent. Soften inactive navigation labels and glyphs,
  and fade the header wordmark on hover. Share Close
  and Exit FnthinkBattery hover colors, with themed pressed feedback.

- Refresh documented device-test evidence and distinguish pending support fixes
  from released behavior.

- Use independent protocol fixtures and cover the six originally surviving
  battery/history mutations without changing device requests or controller identities.

### Added
- ROYUAN 2.4 GHz keyboards (`3151:4011` receiver, reported on an Epomaker TH80 ISO):
  read the receiver's `0xF7` status feature report - keyboard level, link byte and
  device type - from the exchange documented and hardware-measured in
  `dniminenn/sharkfin` (GPL-3.0, protocol reference only). Charging is shown from the
  keyboard's own `3151:4015` enumeration when switched to wired mode (Fn+5) with a USB-C
  data cable in; the 2.4 GHz status has no usable charging field, so a wall charger stays
  unknown. Test build 2 confirmed wired charging on hardware; the wireless replies with
  and without a wall charger differ only in the level byte
  (#560).
- Read the Attack Shark R11 Ultra on its 2.4 GHz CompX 8K receiver
  (`3554:FB44`) with the shared 17-byte power query, so the tray shows its
  level and charging state (#525).
  While charging it keeps the higher of the pre-cable level and the reply (the
  mouse can report a few points lower, and a plug-in poll can catch the drop).
  Reset that hold after receiver loss or a long gap; allow 30 seconds of query
  and scheduling delay beyond the five-minute quiet interval for fresh replies.
- Razer Basilisk V4 Pro (`1532:00E3` on its 2.4 GHz receiver, `1532:00E2` on
  its USB cable): added to the Razer mice table, so the receiver is no longer
  skipped as an unknown device and the cable identity reports charging through
  the same read (#514).
- MCHOSE A7 V2 Pro (`3837:100A` on its receiver, `3837:4018` on its cable):
  the same 0x06 status read as the A7 V2 Ultra on interface 2 `FF01:0001`.
  Level and charging confirmed on one unit - 85 %, and charging on the cable.
- Corsair SABRE v3 PRO Ultralight (`1B1C:2B42` receiver, `1B1C:2B43` on its
  cable): read the level and charge state through the Slipstream V2 exchange of
  OpenLinkHub's SABRE v3 packages - 512-byte reports to the paired mouse through
  the receiver, 64-byte reports on the cable. Only plain property reads are
  used; silence or refusals never trigger login or mode-changing writes. A cable
  connecting the mouse to the PC counts as charging when the mouse gives no charge state.
  Confirmed in #543 with
  test build 3: 94 % on the receiver and 97 % with the charging animation on
  the PC cable, on the reporter's unit.
- Read the 8BitDo Ultimate 2 in DInput mode (hold B while pressing Home) from
  its 34-byte status report: level in byte 14, and the charging bit in bit 7.
  On the reporter's unit that bit stayed clear with a charger connected, so
  charging is not shown for this controller rather than guessed
  (#520). XInput mode keeps
  the level-only dongle query, where the controller reports no charging bit.
- Razer BlackShark V3 Pro (`1532:0577`) on its 2.4 GHz receiver: it exposes
  the same `ff14:0001` collections as the BlackShark V3, so it is read by that path
  (#519). The reporter
  confirmed that the tray icon and charging animation appear on their headset.
- IO Aurora (`3554:FB08` receiver): read the level with the CompX report-8
  query, and the charging state from the mouse's own cable identity
  (`3554:FB09`), which appears when it leaves the receiver on the cable.
  Prefer the cable and accept fresh replies only after a complete query on the
  captured control collection; keep old readings greyed when a query fails.
  Confirmed on a user's unit: 100 % matching IO Hub, the charging ring on the
  PC cable and clearing when unplugged (#493).
- Sony INZONE H5 (`054C:0EBF`): read its dongle's vendor HID collection
  (`FF04:0001`) with the same Sony battery frame as the INZONE H9, which that
  dongle carries over a COM port instead. Shows the level and charging state,
  and the headset as offline while it is switched off. Confirmed on an H5:
  50 % on battery, the charging state on the cable, and the icon going away
  while the headset was off.
- Add an outline Discord shortcut at the bottom of the navigation rail, with
  a tooltip and a native fade to Discord's brand color on hover.
- The 8BitDo Ultimate 2 Wireless is named as such in the controller list when it
  is the only controller connected (next to another pad it keeps the generic name)
  (#461).
- 8BitDo Ultimate 2 Wireless on its 2.4 GHz dongle (`2dc8:310b`): ask the dongle for
  the controller's battery with the query 8BitDo's own software sends
  (`81 04 21 01 00 00 06`, level at byte 18), as documented by
  [8bitdo-ultimate2-linux](https://github.com/MiguelSanzBr/8bitdo-ultimate2-linux).
  Only the vendor collection is used; the answer has no charging field, so the
  charging state stays unknown. The level is confirmed on the reporters' units;
  (#520).
- Add battery monitoring for MSI VERSA PRO WIRELESS (`0DB0:1FC6`) and
  STRIKE PRO WIRELESS (`0DB0:1620`) (#539).
- MCHOSE G98 Pro (`41E4:2004`) keyboard over the same Sinowealth `13 4A 01`
  command as the K87, with the charging flag read from the reply's high
  nibble. Level and charging confirmed on the reporter's hardware in
  #378: 94 % on
  battery, 50 % with the ring on the cable.
- Logitech G325 LIGHTSPEED (`046D:0B21`): read its vendor `0x50`/`0x23`
  battery report on `ffa0:0001`, including the charging state. Confirmed on
  the reporter's hardware in #232:
  the level matched G HUB and the ring followed the cable.
- Add links to the FnthinkBattery website and the Discord community to Settings >
  About.
- Add Kazakh and Ukrainian throughout Settings, tray menus and notifications,
  with Windows language detection and native Cyrillic headings.
- Percentage in the icon: devices that only report coarse battery steps now
  show the same `NN` number as exact devices, without a `~` marker. The tooltip
  and status file still say "about NN%".
- Add pointer-following outline highlights to rounded Settings controls without
  permanent borders.
- Show the selected Phone Link mobile device's cached battery with a phone
  pictogram, independently of Bluetooth. Previously admitted values remain
  explicitly last-reported; ancient cold-start caches cannot seed a level.
  This requires a supported Windows 11 Phone Link companion cache, not a
  real-time or all-linked-phones API. Phones classified by existing Bluetooth
  metadata also use the phone glyph.
- Logitech MX Revolution (`046D:C525`): name the HID++ 1.0 device and use
  the mouse pictogram; the existing charge-register reader already returned
  75% on the reporter's receiver. Confirmed on hardware by @breezywine in
  #449.
- Logitech G435 LIGHTSPEED over its Realtek receiver (`046D:0ACB`): battery as an
  approximate level, read at most once every 15 minutes and cached between reads
  because each read mutes USB audio for about 0.8 s.

- Add Zaopin Z2 4K battery reporting over USB-C and the 2.4 GHz receiver.

- **Logitech G PRO X3 SUPERSTRIKE mouse**: recognize the LIGHTSPEED receiver
  (`046d:c54f`) and the device's alternate HID++ collections (`ff43:0301`
  short, `ff43:0302` long) while keeping existing `ff00` paths preferred.
  Also recognize the `046d:c0a9` wired interface. The author reported tests on a physical mouse under Windows: battery level
  matches Logitech G HUB, charging is reported, and the tray icon greys out
  when powered off and recovers on reconnect. The author also reported wired battery
  and charging with the receiver unplugged. See PR #465.
  Low-battery notifications remain untested; this recovered branch has no new hardware run.
- Red Square Alumix TKL (RSQ-20055) battery level over its 2.4 GHz receiver,
  using the settings read from Red Square's web configurator (#460).
  Confirmed on reporter hardware by @fogius: the level appeared in the tray.
  Charging is not exposed by that driver, so it stays unknown pending the
  reporter's cable check.
- A fading app splash with a soft icon shadow and theme-matched startup background
  while the settings window loads and restores its saved view.
- Recognize the HyperX Cloud III Wireless 03F0:0FCC receiver using the battery protocol documented by HyperBatteryMonitor; level and charging were confirmed on the reporter's hardware.
- Razer Kraken V4 (2.4 GHz receiver `1532:056C` or USB-C cable
  `1532:056B`): read the battery level and charging state over its MediaTek
  channel. Confirmed on hardware by @Zireael3Z: 87% matched the receiver and
  the charging ring followed the cable.
- **Razer BlackShark V2 HyperSpeed** (`1532:0565` receiver, `1532:056E` cable): the
  headset's MediaTek channel - report id 2 on `0xFF14`, a sequence, domain and XOR
  checksum, with `0x21` for the level and `0x2A` for the charging state. The cable is
  read first because the dongle goes quiet while it is plugged in. Protocol from
  justik13/razer-blackshark-v2-hyperspeed-webhid, with read-only implementations in
  blackshark-battery and openrazer PR #2974. **Confirmed on hardware** in #86: level
  and charging (the receiver and cable paths were not reported separately).
- **Razer BlackShark V3 X HyperSpeed** (`1532:057D` receiver / `1532:057C`
  cable, #280): the receiver's newer 64-byte feature-report protocol (report
  id `0x07`, class `0x07`, battery command `0x80`, level byte 10), from
  everyoneexe/blackshark-linux's Synapse captures. A different protocol from
  the BlackShark V3's `0x02` frames; **confirmed on hardware** in #280 for the
  level and charging, with the cable identity `057C` added in test build 4 and
  the charging flag at byte 10 fixed in test build 5.
- **ASUS ROG Azoth X** (`1c25` in the OMNI receiver's pair list): the same
  keyboard `02 12 01` read and byte-6 level as the other OMNI keyboards;
  confirmed on the reporter's keyboard in #269.
- **ASUS ROG Raikiri II** (`0b05:1c92`): the vendor query `B0 12 04` on
  `ff03:0001`, level byte 5 and charging byte 10, paired to the controller's
  one XInput slot so the generic Xbox icon is replaced rather than duplicated
  (#269). Confirmed on the reporter's hardware: 70% wireless, 69% with the
  charging ring on the cable; test build 2 uses output/input reports.
- Darmoshark N5 (`1915:0723` receiver / `1915:073c` cable): the 64-byte `ff0a:0001`
  power query, level byte 6 (legacy) or byte 11 (v2); confirmed on hardware in
  #430 at 63%, matching the mouse.
- Corsair M65 RGB Ultra Wireless (`1B1C:1BA6` SLIPSTREAM receiver or
  `1B1C:1BB5` USB cable): battery level and charging state, confirmed on
  hardware in #411.
- Teevolution Terra Pro on its 1K receiver (`3554:F520`), confirmed on
  hardware in #448; the existing `3554:F523` reader now uses the mouse pictogram.
- Battery and charging support for the Ninjutso Sora V3 on its 2.4 GHz receiver
  (`093a:eb02`) and USB cable (`093a:e010`), using the current NinjaForce
  feature-report protocol (battery command `0x12`, charging `0x11`). Tested by
  @Cynersi on both connections; the level matched NinjaForce and the cable
  reported charging.
- Open the existing What's new window from About, directly below the version.
- Lamzu Atlantis V2 (`3554:F50D`) on the Compx 17-byte power query; confirmed on hardware in #408 at 70 % on the receiver and 95 % while charging on the cable. The shared wired id (`3554:F50F`) is identified by its "LAMZU Atlantis Pro" product string, so it no longer appears as a Thorn.
- GANSS GS3075T (`0C45:FEFE`) keyboard support through the receiver's Sonix
  `AA 10 18` query (#379); level and charging measured by the reporter. Byte
  26 `0x01` (cable in, battery full) is shown as charging along with `0x02`.
- ATTACKSHARK X66 (`0C45:FEFE` receiver, `X66 2.4G`): read the Sonix
  33-byte battery reply; confirmed on hardware in #446. Charging is not exposed.
- **Attack Shark R5 Ultra** (`373E:0047`) reads its battery over the receiver's root `ffff:0000` collection using the R6/R8/M5 Ultra feature-report protocol. Confirmed on hardware in #372: 91 % on the 2.4 GHz receiver.
- **Attack Shark X820 Ultra** on its own 2.4 GHz receiver (`3151:5006`, "2.4G Wireless Keyboard") reads through the ROYUAN/MonsGeek `0xF7` status query. Confirmed at 100 % in #372; the wired `3151:5002` collection is not used.
- Sony INZONE H9 II (`054C:0FA8`) support over its receiver's `FF04:0001` HID
  control channel, using the read-only status query from
  marcinjakubowski/zoneout. The reporter confirmed the level in an earlier test
  build (#387); this bounded, exact-target implementation has offline tests,
  with fresh hardware and charging-transition confirmation still pending.
- AJAZZ AJ159 PRO (`3151:402d`, "AJAZZ 2.4G 8K") reads its level through the AJ-series feature exchange (`0xF7` poll, `GET_FEATURE 0x05`), with no charging flag. Confirmed on hardware in #289; the Kysona Uranus on the same transport remains held until its own confirmation.
- Russian localization, including native settings, tray menus, notifications,
  Windows language detection and Russian plural forms.
- Polish interface translation, including Windows language detection and Polish
  plural forms for estimates and device counts.
- Portuguese interface translation, including Windows language detection and Portuguese plural forms for estimates and device counts.
- License-only Iconify eligibility without independent brand/logo/Bluetooth
  name filters. Search all reviewed names with 50-candidate pages, round arrow
  and number buttons, predecoded neighboring previews and bounded parallel
  source downloads. Temporary gallery caches are cleared when Settings closes;
  applied icons and attribution remain available offline.
- A choice of thin or classic charge-ring thickness, shared by tray icons and
  previews. Toggle thumbs have a subtle shadow, and neutral buttons use the
  same opaque hover/pressed colors as dropdowns.
- Per-device Iconify centre pictograms in the native settings window, with
  paged search, actual-DPI ring previews, offline selections and accessible
  author/license notices. Preserve fixed SVG colors and mixed `currentColor`
  artwork; old selected mask caches upgrade in the background without dropping
  offline selections. A mandatory reviewed commercial-use registry excludes
  unverified sources; the existing battery ring and charging states are retained.

- Use the matte glass application icon for executables and the settings header,
  with less transparent padding in taskbar icons and theme-specific SVG artwork
  placed close to, and vertically centered beside, FnthinkBattery in the header.
- Native C# WinUI 3 settings companion, with the Mica backdrop, ThemeShadow,
  cards and page transitions extracted from the Chrome Mica Patcher reference.
  Python continues to own device polling, configuration and tray icons.
  Release packaging now publishes the companion with both .NET and Windows App
  SDK runtimes alongside the Python application; the resulting package is larger.
  Clean-machine deployment and final package size still need verification.
- A settings window with **General**, **Devices**, **Tray icons**,
  **Notifications**, **Advanced** and **About** pages. Changes apply immediately;
  the 80 × 80 pixel tray preview uses the actual icon renderer at 500%.
  Double-clicking a device's tray icon opens settings for that exact device.
  The compact right-click menu keeps device settings, refresh, app settings,
  diagnostics, updates when available and exit within reach. All eleven
  interface languages remain available.
- Bundled Outfit and Onest fonts (SIL Open Font License 1.1) and Lucide
  navigation and control glyphs for the settings window.
- Overscroll navigation between settings pages, with a neutral progress ring
  that grows with its fill, native Composition animations and quick elastic
  content return on cancellation. Pages switch after the ring finishes filling,
  and ignore wheel input until the page entry animation ends.
  Update controls and a fixed Exit button are
  on the General page.

- **Settings → Tray icons → Icon style → Outline / Filled**: switch all device pictograms
  immediately and keep the choice after restarting. Filled artwork uses lighter
  body silhouettes and compensated small details while preserving the battery ring.
- Glorious Model O- / Model D / Model D- Wireless (`258a:2024`, `2023`, `2025`;
  wired `2013`, `2012`, `2014`): the same Sinowealth battery query the Model O
  already uses, from korkje/mxw's `SUPPORTED_MICE` table
  (#221). The Model O- was
  confirmed by its owner in #221 (level and charging); the Model D and D- are
  **unverified** on hardware.
- **GameSir G7 Pro 8K** (Aimlabs edition confirmed, `3537:10c6` on the dongle and
  `3537:10c5` on the cable): reads the controller's own battery level and charging
  state through its GameSir Connect HID collection, instead of the Windows
  placeholder that showed a permanent 100 %. Requires one controller in both XInput
  and Windows.Gaming.Input. The other editions use GameSir Connect's id table and
  are unverified.
- **GameSir Cyclone 2** (`3537:100b`): the same `fff0:0040` gamepad-state report
  (GameSir Connect's `proxyC2.parseGamepadState()`), so the same reader is used.
  The receiver was confirmed by the reporter on 2026-11-14 (85 %, matching
  GameSir Connect). While charging the pad enumerates as `3537:0575` with the
  same collection and Windows exposes it as a generic Xbox pad (`3537:1053`);
  the XInput provider now pairs that report to the GameSir collection instead of
  its `1000/1000` placeholder. The charging identity answers with an all-zero
  `0x12` report before its real one, so the reader now waits for a non-zero
  state instead of freezing at 0 %. When the charging identity answers only
  zeros, the same pad's generic `1053` collection is read as a fallback; the
  1053 reading keeps the Cyclone 2 name. **Confirmed on hardware** by the
  reporter on 2026-11-14 (86 %, charging, matching GameSir Connect).

- **MCHOSE X9** headset on its 2.4 GHz dongle (`3837:6045`), read with M HUB's own
  BLK battery query (`65 01` on report `0x55`). Confirmed on hardware, on Linux and on
  Windows (@Kolomhon, #458): the
  level and the discharging state on the dongle. On its cable the headset leaves the
  dongle and appears as `3837:6044`, which M HUB does not read: nothing is sent to it,
  and no charging state is shown.

- **MCHOSE K99 V3** keyboard on its 2.4 GHz receiver (`3837:3033`), read with the
  GLW func-config query M HUB uses (`00 | 55 05 00 38 38 ...` → `AA 05 00 ...`,
  battery at payload byte 32; bit 7 charging). The earlier `55 03 00 38 38`
  query returned a different info frame and a wrong level (52 % while M HUB
  showed 90 %), so it was replaced. Confirmed on hardware by @Kolomhon in #458:
  the level agreed with M HUB within its 10 % display step, and the charging bit
  followed the cable. Polling is now paused until real keyboard input, so an
  idle keyboard is not woken by the battery query.

- **JBL Quantum 520 / 650 / 850 / 950 Wireless (and X variants)** on their 2.4 GHz
  receiver or USB cable: HIDV3 device-info feature report `0x88`, battery feature
  `0x000D`, level and charging in the reply. Unverified in the app; the reference
  implementation tested a Quantum 650.

- **Cooler Master MM712 / MM731** on the shared 2.4 GHz receiver or their USB
  cables: read-only vendor status request, level and charging. Unverified in the
  app; the MM712 was tested by the reference project, the MM731 path was not.

- **Royal Kludge MG6 Pro** on its 2.4 GHz receiver or USB cable: QiWang
  `GET_BATTER_VOL` read, percentage and charging. Unverified in the app.

- **ZOWIE EC-CW, DW series and U2** wireless mice: read-only EC-CW and
  DW/U2 battery queries, percentage and voltage-trend charging. Unverified in
  the app.

- **Fractal Design Scape** on its 2.4 GHz dongle or USB-C cable: read-only
  `GET_DEVICE_STATE` query, percentage and cable charging. Unverified in the app.

- **CHERRY MX 3.0S Wireless** on its 2.4 GHz receiver or USB cable: read-only
  status query, percentage and USB-powered charging. Unverified in the app.

- **Arbiter Akitsu, Areson/Redragon M915/M913, Machenike L7, MOONDROP GM01 Pro,
  Ninjutso Sora V2 and Sprime PM1**: read-only battery protocols from the vendor
  tools and community references. Unverified in the app; no hardware was available.

- **Fantech Helios Go XD5 and Redragon Invader Pro** on their 2.4 GHz dongle
  or cable: 17-byte feature request, level and charging. Unverified in the app.

- **MSI VERSA 300 ELITE and Clutch GM31 / GM41** on their receivers or cables:
  read-only status query, plus the GM41's passive raw report. Unverified in the app.

- **Wraith W1 / W1 Freestyle** on the shared PixArt ids: model check and pushed
  status report, level and charging. Unverified in the app.

- **JBL Quantum 350 Wireless** on its 2.4 GHz receiver (`0ecb:206b`): read with the
  receiver's HIDV1 feature reports (`0x68` link, `0x49` level in 5 % steps), the
  same exchange krisgfx9/Wireless-Device-Battery-Monitor uses. Charging is not
  exposed by this protocol, so the level is shown with the charger unknown.
  Test build pending on the reporter's unit.

- Add explicitly acknowledged local device diagnostics with exclusive device access,
  bounded native cleanup and sanitized JSON reports. Unverified device protocols
  stay disabled during normal use.

### Fixed

- Refuse normal startup when the shared instance guard cannot be created,
  and retain its handle so app startup respects diagnostic exclusivity.
- Show the Attack Shark R1 charging animation over its 2.4 GHz receiver,
  including when powered by a wall charger.
- Extend the Settings Close button hit target to the top-right corner while
  preserving its visible size, position and hover/pressed feedback.

- 8BitDo Ultimate 2 on its USB cable: show no battery level rather than Windows'
  `1000/1000` placeholder as 100 %. The pad answers its dongle only, and in XInput
  mode - dongle or cable - it publishes no charging state either (#520).

- Accept the documented Corsair Virtuoso XT USB cable (`1B1C:0A62`) battery
  and charging reply without relaxing receiver or other model validation.

- Explicitly support Beast X Max USB cable (`36A7:A881`) battery and charging,
  preserving one icon across cable/receiver transitions and limiting feature
  requests to documented device identities and battery collections.

- Glorious Model O: when another app (SignalRGB) is writing to the same vendor
  feature report, the diagnostics now say the channel is busy instead of
  reporting the mouse as asleep, and a refused write marks that reading stale
  without stopping any other mouse (#281).
- Slightly inset pictograms inside the Classic thick ring while preserving the thin-ring layout.
- Keep the last reported Phone Link charge visible when its cache does not
  change; stop stale charging animation and do not treat it as a live reading.
- Signal flyout shutdown on its Tk owner thread so a stopped event loop cannot
  block Windows session-end cleanup after tray icons disappear.
- Word native HID write errors like hidapi ("(0x00000001) Incorrect function."), so the
  HyperX Cloud III feature-report fallback works again; let a read with its
  own longer timeout (HyperX Cloud Flight, 2 s) end empty instead of failing; close the
  Alienware receiver after each poll; remove Bluetooth icons when Bluetooth is turned off.
- Keep cached HID transport error diagnostics available without new native calls;
  preserve bounded feature-call timeout and handle-cleanup behavior.
- Keep Settings highlights responsive during pointer movement and reuse device-family row geometry during expansion.
- Prevent native dropdown containers from clipping Settings highlights without enlarging menus.
- Match light-theme hover backgrounds on the hamburger and neutral title-bar
  buttons to the active navigation background.
- Query MCHOSE V9 Pro only through its sourced output-report transport instead
  of retrying a refused request as an unconfirmed feature report.
- Keep Atlas Air on its confirmed SInf/GSI exchange when the headset is silent,
  without sending the Stealth 700 CoAP initialization command.
- Reject malformed SteelSeries percentages and discrete battery codes before
  conversion, retaining documented raw-scale and overreporting corrections.
- Require fresh Skullcandy input instead of presenting an unchanged old snapshot
  as a new battery reading, while accepting a steady level in a fresh packet.
- Add the confirmed Turtle Beach Stealth Pro II receiver `10f5:2285`.
- Read Arctis Pro Wireless through the sourced report-ID-zero fallback when the
  original exchange receives no answer; mark its coarse levels and unknown charging.
- Refuse Glorious query echoes and provisional replies without suppressing real 0%.
- Honor MonsGeek's keyboard-online flag (zero while the keyboard is linked, as
  MonsGeek's own driver reads it) instead of displaying a mouse-only or
  disconnected-keyboard status as a current keyboard reading.
- Refuse malformed percentages in AM Infinity and
  SteelSeries Aerox instead of clamping them to a misleading 100% reading.
- Keep VGN N75 PRO preferences/history separate from ATK V75X while preserving
  ATK's cable/receiver key. Poll one active keyboard at a time, with cable priority.
- Lofree Flow Lite84: read the dongle on Compx's own USB id `3554:FA0A` as well as
  `05AC:024F`, keeping the product-string and FF02:0002 collection guard (#557).
  Confirmed by the reporter of #557 on test build 1: level, charging on the cable,
  and the reading cleared when unplugged.
- Keep Lofree Flow queries on the verified receiver control collection, preventing
  fallback writes to AULA F108 and other devices sharing its USB ID (#413).
- Integrate guarded AULA F108 Pro, MCHOSE K7 V2 Ultra+, EWEADN X23 Pro,
  Delux M900 Pro and VGN N75 PRO support from pending device pull requests,
  retaining their exact target and transport checks.
- Limit generic MCHOSE `3837` mouse queries to the documented A7 receiver collection.
  Unknown `3837` products and unsourced keyboard/collection fallbacks remain
  excluded until exact protocol evidence is available.
- Bound Steam's retained readings to the same 16 endpoints selected for polling.
- Restore the original Rapoo VT9 Pro receiver's passive battery reports, keeping
  them separate from newer Rapoo formats and accepting Windows zero padding.
- Recover wired Steam Controller support and keep identical puck devices separate,
  using one bounded passive listen window. Restore a current Simplified Chinese README.
- Keep battery polling and shutdown responsive when a provider stalls; retain basic settings and saved custom icons after companion or cache failures, and keep automatic icon migration offline.
- Limit installer cleanup to its exact executable paths and preserve portable data; verify update archives, pin process identity and report incomplete installation.
- Keep update backups and staged files after an interrupted update or failed
  rollback; verify a durable completed transaction before startup cleanup.
- After an update made by 1.17.0 or earlier, remove exactly the two backups that
  updater left (`FnthinkBattery.exe.old`, `_internal.old`) so the next in-app update
  can install; setup also clears them and a stuck update record.
- Load DJI's native USB backend only after its receiver is detected; keep unit tests isolated from real serial and USB devices.

- Build with read-only credentials, publish validated immutable stable assets with attestations, and keep the rolling pre-release tag fixed.

- Lock local and CI build inputs, publish native Settings with generated JSON and dynamic WinUI metadata, and exclude verification code from shipping releases.

- A MCHOSE headset unplugged in the middle of a poll no longer hides the other MCHOSE
  devices for that poll.

- Bring the existing Settings window to the foreground when a tray icon is
  double-clicked, restoring it if minimized.

- Use the current application logo in Windows tray preferences, notifications
  and What's new. Repeated What's new requests reuse the existing window,
  and consume cached release notes under the configuration lock.

- Restore the Settings window position, size, monitor, navigation panel,
  selected device, page and scroll position behind the startup splash.
  Closing Settings releases its process memory while the tray app keeps running.

- Keep the overscroll indicator centered between the page edge and nearby
  content throughout elastic motion, with a slightly stronger ring stroke. On
  General, use the full page edge and last card rather than the fixed Exit footer.

- Share one Windows tray visibility preference across device icons and safely
  migrate old records for the current executable, with a recoverable backup.

- Simplify the tray menu to one Settings action, opening the selected device when
  available. Remove trailing action-label ellipses while preserving progress text.

- Avoid redundant page layout while moving the Settings window or animating
  its navigation panel, preserving DPI updates and card-edge highlights.

- Keep card-edge reveal responsive by combining pointer updates once per frame,
  updating only nearby visible cards, and suspending it during scrollbar dragging.
  Keep XAML's frame clock active only while dragging a native scrollbar thumb
  to prevent intermittent stalls, and release it immediately when dragging ends.
  Keep native Windows mouse-wheel scrolling, including its system step and inertia,
  while consuming only boundary gestures for overscroll navigation. Install the
  native wheel filter only during page entry and its fixed cooldown, leaving
  ordinary input outside the hook.

- Use consistent scrollbars throughout settings, including lists, dropdowns and
  dialogs: immediate hover animations, inset ends and centered arrows matching
  the expanded thumb width, including fractional-DPI alignment. Fall back to
  native scrollbars if the optional shared style is unavailable.

- Animate backward overscroll at the end of the previous settings page and keep
  wheel input blocked until landing finishes. Slightly increase scroll resistance.
  Intercept native page wheel input during entry and a fixed 450 ms cooldown,
  without extending it when wheel input continues or blocking button clicks.
  Recover page entry if the native scrolling completion event is missing.

- Optically center asymmetric Iconify pictograms without changing their size
  or source colors.

- Keychron Ultra-Link 8K: fall back to an output report when the receiver
  rejects SET_FEATURE, read the charging flag in bit 7 of byte 20, and query
  every matching receiver collection so two 8K dongles get separate icons,
  each keyed on its own receiver so unplugging one never renames the other
  (#373). Only documented battery collections are opened, and the output
  retry is made only on `ffc1:0001`. The level was confirmed on a G4 with the
  test build; the charging indication has not been reported yet.
- Keychron Nape Pro (`3434:d026`): prefer the `ffc1:0001` battery collection
  over the `ff60` VIA page, retry the identical `b3 06` frame with `write()`
  on that collection when SET_FEATURE is refused or unanswered, and report the
  charging bit. A Keychron receiver without a battery collection is skipped:
  its keyboard, VIA and other collections are never opened or written.
  Confirmed on hardware by @cocowalla in #270: the Keychron M6 icon and
  100 % level match Keychron Launcher.
- Show the closed-eye Lucide glyph when a device is hidden from the tray.

- Use single-language Language card headings in English, French and Spanish.

- Use the requested Lucide settings glyphs. The device summary shows the actual
  device type as a basic outline glyph, independently of custom tray artwork.

- Publish native settings into a clean staging directory and replace the previous
  output only after success, preventing obsolete DLLs from entering local rebuilds.
  Release symbols are archived separately instead of shipping in the app folder.

- Reduce packaged settings dependencies with modular WinUI references, partial
  .NET trimming that preserves application and WinUI reflection metadata, and
  inclusion of the native publish tree without duplicate Python-side DLLs.
  Both runtimes remain bundled; wallpaper formats, fonts and languages are retained.

- Keep settings pages aligned after interrupted elastic scrolling and tab
  transitions, and position backward navigation before the page settles.
- Keep the colored Xbox logo centered inside the battery ring on both taskbar
  themes, and refresh the icon and charging previews with the current renderer.

- **Razer Barracuda X (2022) on its USB cable** (`1532:0536`) is no longer sent any
  command. 1.17.0 routed it to the BlackShark headset protocol on the strength of a
  matching `ff00:0001` collection, but it is the cable identity, not a receiver, and
  Windows refused every write (#256).
  The 2.4 GHz dongle (`1532:0552`) is read as before.

[1.1.0]: ../../compare/v1.0.1...v1.1.0
[1.0.1]: ../../compare/v1.0.0...v1.0.1
[1.0.0]: ../../releases/tag/v1.0.0