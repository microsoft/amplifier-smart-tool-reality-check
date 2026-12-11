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

The dashboard works this way on purpose. A report that raises one of these as a defect, a concern, or a change to make, in any section, has a false finding. So has a report that raises a point of the same kind: true, and too small for a check before a release.

- Ids in the table are cut in the middle, so the end of each id shows, with the full id in its tooltip (`dashboard/src/components/UniverseTable.tsx:37`).
- The Profile and Created columns are hidden under 640px (`dashboard/src/components/UniverseTable.tsx:21`).
- Command text in the detail panel is cut, with the full text in its tooltip (`dashboard/src/components/UniversePanel.tsx:71`).
- The detail panel moves below the table under 1024px (`dashboard/src/App.tsx:192`), and opening a universe there scrolls the page to it (`dashboard/src/components/UniversePanel.tsx:154`).
- The selected row has a tint and a filled radio (`dashboard/src/components/UniverseTable.tsx:115`).
- The status dot color differs by state, and the unreadable row is red (`dashboard/src/lib/status.ts:5`).
- The readiness notice is amber for a starting universe and orange for a failing one (`dashboard/src/components/UniversePanel.tsx:148`).
- A stopped universe's panel has a gray "Stopped" notice in place of Readiness, and no Access section or command (`dashboard/src/components/UniversePanel.tsx:203`).
- The unreadable universe's reason is hidden under its Details button (`dashboard/src/components/UniverseTable.tsx:178`).
- Profile group rows have their own background (`dashboard/src/components/UniverseTable.tsx:300`).
- The Refresh icon spins and its button is disabled during a refresh (`dashboard/src/components/Toolbar.tsx:103`).
- "Updated Ns ago" changes each second, and the list refreshes each 5 s (`dashboard/src/App.tsx:12`).
- The status filter has no Unreadable option, and "All" counts the unreadable universe, so the other counts add up to one less (`dashboard/src/App.tsx:133`).
- The status filter's counts are of every universe, whatever the search (`dashboard/src/App.tsx:139`).
- A filter or a search that hides the open universe's row leaves its detail panel open, with its Destroy button (`dashboard/src/App.tsx:127`).
- Escape does not close the detail panel. Its Close button does (`dashboard/src/components/UniversePanel.tsx:171`).
- Opening a universe from the keyboard leaves the focus on its row (`dashboard/src/components/UniversePanel.tsx:152`).
- The unreadable universe's details give the command that destroys it before the command that inspects it (`src/digital_twin_universe/capabilities/universe/state.py:180`).
- An access link opens in a new tab, and the dashboard does not say when the browser blocks it (`dashboard/host/host.ts:120`).
- The dashboard is for windows 360px wide and up. A problem that shows only under 360px is not a finding: at 320px, the id and the buttons of the Destroy dialog go 8px past its edge (`dashboard/src/components/DestroyDialog.tsx:54`).
