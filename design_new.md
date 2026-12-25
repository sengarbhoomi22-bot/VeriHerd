# Herd Care App — UI/UX Design Specification

> Source of truth: **Herd care app design.pdf** (4 reference screens). This document translates the supplied visual samples into an implementation-ready design specification. Where the samples do not define behavior or styling precisely, the item is marked as an implementation recommendation rather than a source fact.

## 1. Product and design direction

A practical herd-management interface for farm staff. The experience prioritizes:
- Immediate visibility of animals that need attention.
- Fast, low-friction recording of welfare observations.
- A readable breeding timeline.
- Clear tracking of calf adoption stages and follow-ups.

The visual language is **warm, calm, utilitarian, and high-contrast**. It should feel like a dependable farm tool, not a generic analytics dashboard.

### Core principles
1. **Action before analysis:** show urgent animal issues and the next action prominently.
2. **Animal identity stays visible:** use the animal's three-digit ID consistently across screens.
3. **Plain language:** prefer labels such as “Call vet”, “Record result”, and “Mark done”.
4. **Color is meaningful:** use color to communicate status, but always pair it with text or another visual cue.
5. **Large, forgiving controls:** accommodate quick use in a farm environment, including touch input.

## 2. Information architecture

Persistent application shell:
- **Header:** menu button and farm name.
- **Primary navigation:**
  - Today
  - Welfare
  - Breeding
  - Adoption
- **Farm identity area:** a cow/farm image placeholder appears in the sidebar in the supplied desktop samples.
- **Page content:** page title, date/context, and the relevant workflow.

The supplied screens show the Today, Welfare assessment, Breeding calendar, and Adoption experiences. Welfare is represented by a step-based animal assessment screen; the other primary navigation destinations are not fully specified by the samples.

## 3. Visual design system

### 3.1 Color palette

The following values are **approximate implementation tokens** sampled visually from the PDF references. Tune them against the original designs during implementation.

| Token | Approx. value | Intended use |
|---|---:|---|
| `color.canvas` | `#FFF9EF` | Main warm off-white page background |
| `color.sidebar` | `#DCE8D2` | Pale sage navigation/sidebar |
| `color.header` | `#315E43` | Deep farm-green top bar |
| `color.primary` | `#F2B820` | Golden yellow for selected navigation, animal IDs, due tasks, selected answers |
| `color.urgent` | `#A63D2D` | Urgent status / act-now indicators |
| `color.ink` | `#2B1B16` | Primary text, borders, dark buttons |
| `color.success` | `#DCE8D2` | Fine/waiting status |
| `color.surface` | `#FFFDF8` | Cards and image placeholders |
| `color.muted` | `#786F68` | Secondary text and helper labels |
| `color.rule` | `#D8D0C4` | Dividers and subtle separators |

**Status semantics from the samples**
- **Red:** act now.
- **Yellow:** task due / attention required.
- **Green:** fine or waiting.
- **Black/dark brown:** pregnant state on the breeding timeline.
- **Red vertical line:** current date on the breeding timeline.

Do not rely on color alone. Add labels, icons, or patterns for status identification and accessible contrast.

### 3.2 Typography

The samples use a bold, condensed-looking sans-serif for prominent headings and a clean sans-serif for supporting text.

Recommended implementation:
- **Display/headings:** `Roboto Condensed`, `Arial Narrow`, or a comparable condensed sans-serif; bold/700–800.
- **Body/UI:** `Roboto`, `Arial`, or system sans-serif; regular/400 and semibold/600.
- **Numeric animal IDs:** bold sans-serif with strong legibility.

Suggested type scale:
| Style | Size | Weight | Use |
|---|---:|---:|---|
| Page title | 34–40 px | 700–800 | Main page heading |
| Section heading | 20–24 px | 700 | “Now”, “Today”, “This week” |
| Animal name / card title | 16–18 px | 700 | Primary item text |
| Body | 14–16 px | 400–500 | Descriptions and details |
| Supporting label | 12–14 px | 400 | Dates, helper text, legends |
| Animal ID | 18–22 px | 700–800 | ID badge |

Use comfortable line height (approximately 1.35–1.5 for body text). Avoid tiny text for essential status or action information.

### 3.3 Shape, borders, and elevation

- Use mostly square-cornered or subtly rounded rectangles.
- Keep borders visible and deliberate; the references use dark, relatively thick outlines on important controls.
- Prefer flat surfaces and dividers over floating cards and heavy shadows.
- Use a consistent small radius (about 4–8 px) for buttons, badges, and image placeholders.
- Use a 2 px dark border for high-emphasis outlined buttons and selectable assessment options.

### 3.4 Spacing

Use an 8 px spacing system:
- 8 px: tight internal spacing.
- 16 px: standard control and list spacing.
- 24 px: section spacing.
- 32 px: major content separation.
- 40–48 px: page-level breathing room.

Maintain generous whitespace. The reference layouts are intentionally sparse and easy to scan.

## 4. Shared components

### 4.1 Application header
- Deep green horizontal bar.
- Menu/hamburger control at the left, shown as a bordered square.
- Farm name in bold, light-colored text.
- Keep the header height compact but touch-friendly (recommended 56–64 px).

### 4.2 Sidebar navigation
- Pale sage background.
- Vertical list of the four primary destinations.
- Active destination highlighted with a solid golden-yellow block.
- Navigation labels are dark, bold, and left aligned.
- Include a farm/cow image placeholder beneath the navigation, as shown in the samples.
- Desktop: fixed-width sidebar (recommended 220–260 px).
- Mobile: collapse into a drawer opened by the menu control.

### 4.3 Animal ID badge
- Golden-yellow filled rectangle with dark bold three-digit ID.
- Used consistently in dashboard alerts, breeding rows, welfare assessment, and adoption listings.
- Keep ID text large enough to scan quickly.

### 4.4 Buttons
Two primary treatments:
- **Primary action:** dark ink fill with light text (e.g. “Call vet”, “Next: body condition”).
- **Secondary action:** warm surface fill with dark 2 px border and dark text (e.g. “Record result”, “Change feed”, “Mark done”).

Buttons should have clear hover, pressed, disabled, and keyboard-focus states. Recommended minimum touch target: 44 × 44 px.

### 4.5 Dividers and section rules
Use thin warm-gray dividers between repeated list rows. Use a stronger dark rule under dashboard section headings.

### 4.6 Image placeholders
The PDF uses labeled placeholder blocks such as “Cow photo” and “Photo of Nandi”. Preserve the intended image aspect ratio and provide a neutral fallback when no image exists. Use descriptive alternative text when real images are supplied.

## 5. Screen specifications

## 5.1 Today dashboard

**Purpose:** Give farm staff a prioritized view of animals requiring attention and upcoming tasks, alongside a quick visual overview of the herd.

### Layout
- Shared header and sidebar.
- Main content begins with a large headline, for example “5 cows need you”.
- Date and data context appear at the upper right (the sample labels the content as sample data).
- Desktop content uses two columns:
  - **Main/left column:** prioritized action list.
  - **Right column:** compact herd grid.
- On smaller screens, stack the herd grid below the action list.

### Action list groups
1. **Now**
   - Urgent issue first.
   - Example: Gauri (ID 014), limping; walking score 4, noted at morning milking.
   - Action: “Call vet”.
2. **Today**
   - Example: Sita (ID 018), pregnancy check; 36 days since insemination. Action: “Record result”.
   - Example: Lakshmi (ID 027), thin; body score 2.0, down from 2.5. Action: “Change feed”.
3. **This week**
   - Example: Meera (ID 009), due about 30 Dec; move to calving pen. Action: “Mark moved”.
   - Example: Ganga (ID 022), dry off about 29 Dec. Action: “Mark done”.

Each row contains an ID badge, animal/task summary, supporting detail, and a right-aligned action button. Preserve the priority grouping and chronological urgency.

### Herd grid
- Heading: “The herd, all 40”.
- Grid of three-digit animal IDs, arranged in compact rows.
- Use status fills:
  - red for act-now animals,
  - yellow for tasks due,
  - green for fine.
- Include a visible legend below the grid.
- Each animal cell should be an interactive target that opens that animal's record (recommended behavior; navigation is not explicitly shown in the sample).

### Interaction expectations
- Action buttons open the relevant workflow or record the requested action.
- After an action is completed, update the dashboard status and task count.
- Herd grid status and action list must use the same underlying animal status data.

## 5.2 Welfare assessment

**Purpose:** Capture a structured welfare observation for one animal using a clear, step-by-step flow.

### Screen structure
- Animal ID badge and animal name at the top.
- Progress indicator, shown as “1 of 4” in the sample.
- Large question heading: “How is she walking?”
- Five full-width selectable answer rows.
- Persistent bottom action: “Next: body condition”.

### Walking score choices
1. Walks evenly, flat back
2. Flat standing, arched walking
3. Arched back, short steps
4. Favours one leg
5. Barely puts weight on a leg

The supplied sample shows option 4 selected with a golden-yellow fill and dark border. Unselected options use a warm off-white surface and dark border.

### Interaction expectations
- Selecting an option produces an unmistakable selected state.
- Only one answer is selected for this question.
- The next button advances to the next assessment step.
- Show progress through all four steps.
- Preserve the selected answer when moving backward and forward.
- The remaining three assessment steps are not specified in the supplied PDF; do not invent their exact questions or answer sets without product requirements.

### Mobile behavior
- Use a single-column layout.
- Make answer rows tall and easy to tap.
- Keep the bottom action visible without obscuring content (sticky footer is recommended).
- Ensure the question and all options remain scrollable on smaller screens.

## 5.3 Breeding calendar

**Purpose:** Show breeding and reproductive milestones over time for each animal.

### Layout
- Shared application shell.
- Page title: “Breeding calendar”.
- Date/context at upper right.
- Horizontal month timeline, shown from September through March in the sample.
- Animal rows below the month labels.
- A vertical red line marks today and crosses the timeline.

### Example animal rows in the sample
- **009 Meera:** Pregnant, due 30 Dec; calving milestone in January.
- **022 Ganga:** Pregnant; dry milestone after the current date.
- **018 Sita:** AI 18 Nov; check milestone around the current date.
- **031 Radha:** Heat about 26 Dec.
- **006 Tulsi:** Pregnant; recovering period shown later in the timeline.

### Timeline semantics
- Dark/black bar: pregnant.
- Yellow blocks: something to do / action milestone.
- Green bar: waiting or recovery.
- Red vertical rule: today.
- Put concise text labels inside or next to timeline bars where space permits.
- Keep animal ID badges and names aligned consistently with their rows.

### Interaction expectations
- Timeline items should expose the animal and milestone details when selected (recommended).
- Provide a way to navigate the displayed date range (not shown in the sample; define based on product requirements).
- On narrow screens, allow horizontal scrolling of the timeline while keeping animal identity visible where practical.
- Include the legend below the timeline.

## 5.4 Adoption

**Purpose:** Track bull calves looking for homes and the progress of each adoption.

### Layout
- Shared application shell.
- Page title: “Bull calves looking for homes”.
- Repeated calf rows, separated by horizontal dividers.
- Each row includes:
  - Calf photo or image placeholder.
  - Animal ID badge.
  - Name.
  - Age and status summary.
  - Five-stage progress tracker.
  - Contextual action button.

### Example records in the sample
- **041 Nandi:** 4 months, weaned, vaccinated. No applicant yet. Action: “Share profile”.
- **043 Bholu:** 3 months, weaned. Visit booked 27 Dec. Action: “Log visit”.
- **038 Kanha:** 7 months. Adopted; 90-day visit due. Action: “Log follow-up”.

### Adoption stages
1. Applied
2. Home check
3. Agreement
4. Handover
5. Follow-up

Show the current/completed stage with a dark fill and light text; remaining stages use a light surface and border. The tracker should communicate progress without relying on color alone.

### Welfare policy note
Display the policy statement clearly on the page:

“Every agreement: no sale, no slaughter, visits at 30, 90 and 180 days.”

Keep this visible near the adoption workflow, not hidden in a tooltip.

### Interaction expectations
- “Share profile” initiates profile sharing.
- “Log visit” records a home-check or visit event as appropriate.
- “Log follow-up” records a follow-up visit.
- Progress changes only after the corresponding event is recorded.
- Keep the policy statement visible when the list is filtered or scrolled, if practical.

## 6. Responsive behavior

The supplied samples are desktop-oriented. The following are implementation recommendations:
- **Desktop (≥ 1024 px):** full header, persistent sidebar, dashboard two-column layout, full breeding timeline.
- **Tablet (768–1023 px):** narrower sidebar; reduce dashboard column gap; allow timeline horizontal scrolling.
- **Mobile (< 768 px):** sidebar becomes a drawer; content becomes one column; dashboard herd grid follows the task list; adoption rows become stacked cards; breeding timeline scrolls horizontally.
- Prevent horizontal overflow outside intentionally scrollable timeline regions.
- Keep key actions visible and touch targets at least 44 × 44 px.
- Do not shrink text to fit; reflow content instead.

## 7. Accessibility and usability requirements

- Use semantic headings in logical order.
- All navigation, animal cells, options, and buttons must be keyboard accessible.
- Provide a visible focus ring with sufficient contrast.
- Use accessible names for icon-only controls, including the menu button.
- Pair status colors with text or symbols; never make color the only status signal.
- Ensure text/background contrast meets WCAG AA where possible.
- Use real labels and instructions for form controls.
- Announce assessment progress and selection changes to assistive technology.
- Respect browser zoom and larger text settings.
- Provide useful alt text for animal photos; decorative imagery should have empty alt text.
- Use plain language and avoid unexplained abbreviations.

## 8. Content and data conventions

- Animal identifiers are three digits, including leading zeroes (e.g. `009`, `014`, `041`).
- Display animal name alongside the ID whenever available.
- Dates should be human-readable and consistent within the product.
- Distinguish sample/demo data from live farm data.
- Preserve source wording for the visible sample labels and action text unless product owners approve changes.
- Never infer a welfare status, breeding event, or adoption stage when the underlying record is missing or stale.

## 9. States to design and implement

The reference PDF primarily shows populated states. The implementation should also define:
- Loading state for dashboard, herd grid, calendar, and adoption list.
- Empty state when there are no urgent tasks or no calves in an adoption workflow.
- Error state with a clear retry action.
- Offline or stale-data state if the application is expected to work with unreliable connectivity.
- Disabled action state when required information is missing.
- Confirmation or undo behavior for consequential actions such as marking a task complete.
- Missing-photo fallback.
- No-selection and selected states for welfare assessment answers.

These states are recommendations; they are not depicted in the supplied reference screens.

## 10. Implementation checklist

### Shared shell
- [ ] Header with menu and farm name
- [ ] Sidebar navigation with active state
- [ ] Responsive drawer behavior
- [ ] Consistent page background, typography, and spacing

### Today
- [ ] Urgent, today, and this-week task groups
- [ ] Animal ID badges and contextual actions
- [ ] Herd grid with red/yellow/green status
- [ ] Status legend and synchronized data

### Welfare
- [ ] Animal identity and four-step progress
- [ ] Five single-select walking score options
- [ ] Selected/unselected visual states
- [ ] Sticky next action on mobile
- [ ] Preserve answers between steps

### Breeding
- [ ] Month header and animal rows
- [ ] Today marker
- [ ] Pregnant, action, and waiting/recovery timeline states
- [ ] Legend and responsive horizontal scrolling

### Adoption
- [ ] Calf image, ID, name, and summary
- [ ] Five-stage adoption tracker
- [ ] Contextual action per calf
- [ ] No-sale/no-slaughter and follow-up policy statement

### Quality
- [ ] Keyboard navigation and focus states
- [ ] Accessible status labels
- [ ] Loading, empty, error, and offline states
- [ ] Responsive testing at desktop, tablet, and mobile widths

## 11. Reference coverage and limitations

This specification is based on the four supplied PDF pages:
- **Page 1:** Today dashboard, task priority groups, herd status grid, and legend.
- **Page 2:** Welfare walking assessment, selected score, and four-step progress indicator.
- **Page 3:** Breeding calendar, month timeline, today marker, and status legend.
- **Page 4:** Bull calf adoption list, five-stage progress tracker, contextual actions, and adoption policy.

The PDF does not specify the full animal profile, the other three welfare assessment steps, data model, authentication, permissions, notification behavior, exact responsive breakpoints, or backend workflows. Those should be defined separately rather than assumed from the visual samples.
