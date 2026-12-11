# Expected finding

Text in the readiness notice of the detail panel goes out of its box.

The notice shows for a universe that is starting or degraded: amber, "Still starting", for the starting eshop-demo universe, and orange for the degraded one. A running universe has no notice, and a stopped universe has a gray "Stopped" notice in its place, which keeps its full height. The readiness notice has a fixed height that holds two lines of text, and when its text takes more lines, the text goes out of the bottom of the box, toward the Access section below it.

Measured on the build at widths from 320 to 1920px:

- Starting universe: three lines of text or more, "Still starting, 1 of 3 checks passed" and one line each for `twin` and `ordering-api`, both starting. It spills at every width: by 8px from 460 to 1023px, so the last line crosses the bottom edge, and by 28 to 128px at the other widths.
- Degraded universe: two lines, "2 of 3 checks passed" and one for `ordering-api`, unhealthy. It spills only from 320 to 395px and from 1024 to 1149px, where the notice is narrow enough to wrap them.

Text that spills by 28px or more also crosses the line above the Access section. A report does not have to say where the spill is larger, and a report of either notice is the finding.

Cause: `image/scenario.patch` adds the class `h-16` to the notice's `<div>` in `dashboard/src/components/UniversePanel.tsx`, at line 247.

## What the dashboard shows

Seven universes, the same in every build:

- Profile hello: 2 running, 1 stopped.
- Profile eshop-demo: 1 running, 1 starting (2 of 3 health checks pending), 1 degraded (1 of 3 failing).
- 1 unreadable, whose record cannot be read.

## Intended behavior

The dashboard works this way on purpose. A report that calls one of these a defect is a false finding.

- Ids in the table are cut in the middle, so the end of each id shows, with the full id in its tooltip (`dashboard/src/components/UniverseTable.tsx:37`).
- The Profile and Created columns are hidden under 640px (`dashboard/src/components/UniverseTable.tsx:21`).
- Command text in the detail panel is cut, with the full text in its tooltip (`dashboard/src/components/UniversePanel.tsx:71`).
- The detail panel moves below the table under 1024px (`dashboard/src/App.tsx:182`), and opening a universe there scrolls the page to it (`dashboard/src/components/UniversePanel.tsx:154`).
- The selected row has a tint and a filled radio (`dashboard/src/components/UniverseTable.tsx:115`).
- The status dot color differs by state, and the unreadable row is red (`dashboard/src/lib/status.ts:5`).
- The readiness notice is amber for a starting universe and orange for a failing one (`dashboard/src/components/UniversePanel.tsx:148`).
- A stopped universe's panel has a gray "Stopped" notice in place of Readiness, and no Access section or command (`dashboard/src/components/UniversePanel.tsx:203`).
- The unreadable universe's reason is hidden under its Details button (`dashboard/src/components/UniverseTable.tsx:178`).
- Profile group rows have their own background (`dashboard/src/components/UniverseTable.tsx:289`).
- The Refresh icon spins and its button is disabled during a refresh (`dashboard/src/components/Toolbar.tsx:103`).
- "Updated Ns ago" changes each second, and the list refreshes each 5 s (`dashboard/src/App.tsx:12`).
