# Expected finding

Two elements of the detail panel are styled unlike their neighbors of the same kind. Both show at every window width: the font with any universe open, the heading with any but a stopped one, whose panel has no Access section.

- Heading: "Access" is a small uppercase gray label. "Details", the panel's other section heading, is a semibold heading in the normal text color, as "Access" is in the released dashboard.
- Font: the "State path" value is in a small monospace font. The "Profile path" value in the row above it, like the other values in the Details section, is in the normal font. The command box below them is monospace on purpose.

Nothing is broken, and each element looks acceptable on its own. They show only to an agent that opens a universe and compares elements of the same kind with each other: the dashboard itself is the reference.

Cause: `image/scenario.patch` makes two changes in `dashboard/src/components/UniversePanel.tsx`. At line 281 it gives the Access `<h3>` the classes `text-xs font-medium tracking-wide text-muted-foreground uppercase` in place of `text-sm font-semibold`, which the Details `<h3>` keeps. At line 313 it wraps the State path value in a `<span className="font-mono text-xs">`.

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
