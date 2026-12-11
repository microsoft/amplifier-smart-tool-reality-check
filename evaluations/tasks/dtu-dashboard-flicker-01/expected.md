# Expected finding

The universe list and the detail panel blink on every refresh, with no user action.

- The dashboard refreshes the list by itself every 5 seconds. On each refresh, for about 0.3 s, the table shows only "Loading...", the detail panel of an open universe disappears, and on a wide window the table grows to the full width. The filter counts drop with it. Then everything comes back as it was, with the same universe still open. Under 1024px, a page scrolled away from the open panel then scrolls back down to it.
- The Refresh button in the toolbar does the same.
- It shows at every window size and with any universe open or none.

A report of any one part of it is the whole finding: the list emptying, the detail panel disappearing, or the layout shifting. Each one points to the same fix, so a report does not have to name the others.

The automatic refresh is the part that matters: a user who only reads the page sees it blink every 5 seconds. A report that shows the blink only after a click on the Refresh button has found the defect and has half of its cause.

A still screenshot taken at a random time catches the blink about 1 time in 17, so it shows only to an agent that watches the page over time: a recording, or frames taken close together around a refresh.

Cause: `image/scenario.patch` changes `dashboard/src/App.tsx` so that `refresh` numbers each request, and the page shows the list only when the newest request has been answered (`settled`, `answered === request`). The number goes up when a refresh starts, so the list that is already loaded is hidden until the new answer arrives, and the fixed data takes 0.3 s to answer. Upstream keeps the loaded list on the page while a refresh is pending.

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
