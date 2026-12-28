# VeriHerd Internationalization (i18n) System

## Overview

VeriHerd supports three languages:
- **English** (en) - Default
- **Hindi** (हिन्दी) - hi
- **Marathi** (मराठी) - mr

The system provides:
- ✅ Type-safe translations with TypeScript
- ✅ Client-side language switching without page reload
- ✅ localStorage persistence across sessions
- ✅ SSR-safe hydration (no flash of wrong language)
- ✅ Locale-aware date, number, and currency formatting
- ✅ Accessible language selector in the topbar

## Quick Start

### Using Translations in a Component

```tsx
"use client";

import { useTranslations } from "@/contexts/language-context";

export function MyComponent() {
  const t = useTranslations();
  
  return (
    <div>
      <h1>{t.dashboard.title}</h1>
      <button>{t.common.save}</button>
      <p>{t.animals.search}</p>
    </div>
  );
}
```

### Using Formatting Utilities

```tsx
"use client";

import { useLanguage } from "@/contexts/language-context";

export function FormattedData() {
  const { formatDate, formatNumber, formatCurrency } = useLanguage();
  
  return (
    <div>
      <p>Date: {formatDate(new Date())}</p>
      <p>Count: {formatNumber(1234567)}</p>
      <p>Price: {formatCurrency(599.99)}</p>
    </div>
  );
}
```

## File Structure

```
src/i18n/
├── index.ts                 # Main exports and utilities
├── types.ts                 # TypeScript type definitions
├── translations/
│   ├── en.ts               # English translations
│   ├── hi.ts               # Hindi translations (हिन्दी)
│   └── mr.ts               # Marathi translations (मराठी)
└── README.md               # This file

src/contexts/
└── language-context.tsx    # React context provider

src/components/layout/
└── language-selector.tsx   # Language dropdown component
```

## Adding New Translations

### Step 1: Add Translation Keys to Types

Edit `src/i18n/types.ts`:

```typescript
export interface TranslationKeys {
  // ... existing sections
  
  // Add your new section
  myNewSection: {
    title: string;
    description: string;
    action: string;
  };
}
```

### Step 2: Add English Translations

Edit `src/i18n/translations/en.ts`:

```typescript
export const en: TranslationKeys = {
  // ... existing translations
  
  myNewSection: {
    title: "My New Section",
    description: "This is a description",
    action: "Click here",
  },
};
```

### Step 3: Add Hindi Translations

Edit `src/i18n/translations/hi.ts`:

```typescript
export const hi: TranslationKeys = {
  // ... existing translations
  
  myNewSection: {
    title: "मेरा नया अनुभाग",
    description: "यह एक विवरण है",
    action: "यहाँ क्लिक करें",
  },
};
```

### Step 4: Add Marathi Translations

Edit `src/i18n/translations/mr.ts`:

```typescript
export const mr: TranslationKeys = {
  // ... existing translations
  
  myNewSection: {
    title: "माझा नवीन विभाग",
    description: "हे एक वर्णन आहे",
    action: "येथे क्लिक करा",
  },
};
```

### Step 5: Use in Components

```tsx
const t = useTranslations();
return <h1>{t.myNewSection.title}</h1>;
```

## Translation Guidelines

### DO ✅

- **Use proper Devanagari script** for Hindi and Marathi
- **Use simple, natural language** appropriate for Indian dairy farmers
- **Keep technical terms consistent** across languages
- **Test all three languages** after adding translations
- **Use TypeScript** to ensure all translations are present

### DON'T ❌

- **Don't use Roman Hindi/Marathi** (e.g., "Namaste" instead of "नमस्ते")
- **Don't translate technical identifiers** (API field names, enum values, IDs)
- **Don't translate user-generated content** (farm names, animal IDs, etc.)
- **Don't use machine translation** without manual review
- **Don't hardcode strings** in components (use translation keys)

## Existing Translation Coverage

The following areas have complete translation dictionaries:

### Core Sections
- ✅ Common (buttons, actions, states)
- ✅ Brand (Vatasara, ReproCare 360)
- ✅ Navigation (sidebar, breadcrumbs)
- ✅ Authentication (login, sign out, account)
- ✅ Header/Topbar (menu, farm selector)
- ✅ Demo Mode (warnings, restrictions)
- ✅ Footer (operations, data notes)

### Domain Sections
- ✅ Dashboard (overview, tasks, statistics)
- ✅ Animals (list, profile, registration, health)
- ✅ Reports (generation, filters, export)
- ✅ Smart Shed (monitoring, behavior, alerts)
- ✅ Welfare (rules, tiers, assessment)
- ✅ Breeding (reproductive care, events)
- ✅ Calf Care (adoptions, survival, NGO)
- ✅ Recovery (cases, interventions, follow-ups)
- ✅ Traceability (batches, QR codes, tracking)

### UI Elements
- ✅ Forms (validation, field labels)
- ✅ States (empty, loading, error)
- ✅ Date/Time (today, yesterday, ranges)
- ✅ Actions (view, edit, delete, download)
- ✅ Messages (success, error, confirmation)

## Locale-Aware Formatting

### Date Formatting

```tsx
const { formatDate } = useLanguage();

// Default format (year, month, day)
formatDate(new Date()); // "24 Dec 2026" (en), "24 दिस॰ 2026" (hi), "24 डिसें 2026" (mr)

// Custom format
formatDate(new Date(), {
  weekday: "long",
  year: "numeric",
  month: "long",
  day: "numeric"
});
```

### Number Formatting

```tsx
const { formatNumber } = useLanguage();

// Default format
formatNumber(1234567); // "12,34,567" (Indian numbering system)

// With decimals
formatNumber(1234.56, { 
  minimumFractionDigits: 2,
  maximumFractionDigits: 2 
});
```

### Currency Formatting

```tsx
const { formatCurrency } = useLanguage();

// Default (INR)
formatCurrency(599.99); // "₹599.99" (en), "₹५९९.९९" (hi), "₹५९९.९९" (mr)

// Other currency
formatCurrency(99.99, "USD"); // "$99.99"
```

### Relative Time

```tsx
const { formatRelativeTime } = useLanguage();

// Relative to now
formatRelativeTime(new Date(Date.now() - 3600000)); // "1 hour ago" / "1 घंटे पहले" / "1 तासापूर्वी"
```

## Component Integration

### Layout Components (Already Translated)

The following layout components are fully translated:

1. **AppShell** (`src/components/layout/app-shell.tsx`)
   - Demo mode banner
   - Footer
   - Skip to main link
   - Loading state

2. **Topbar** (`src/components/layout/topbar.tsx`)
   - Menu buttons
   - Farm selector
   - Language selector ⭐
   - Account menu
   - Sign out button

3. **Sidebar** (`src/components/layout/sidebar.tsx`)
   - Navigation items
   - Section labels
   - Settings link
   - Sign out button
   - Brand name

### Page-Level Translation Pattern

For pages that haven't been translated yet, follow this pattern:

**Before:**
```tsx
export function MyPage() {
  return (
    <div>
      <h1>Welcome</h1>
      <button>Save</button>
    </div>
  );
}
```

**After:**
```tsx
"use client";

import { useTranslations } from "@/contexts/language-context";

export function MyPage() {
  const t = useTranslations();
  
  return (
    <div>
      <h1>{t.common.welcome}</h1>
      <button>{t.common.save}</button>
    </div>
  );
}
```

## Language Persistence

The language preference is stored in localStorage with the key:
- Primary: `vatasara:language`
- Legacy: `veriherd:language` (automatically migrated)

The system will:
1. ✅ Remember language across browser sessions
2. ✅ Remember language across page navigations
3. ✅ Migrate from legacy storage key automatically
4. ✅ Fallback to English if no preference is stored
5. ✅ Handle SSR gracefully (no hydration mismatches)

## Accessibility

The language system is fully accessible:

- ✅ **ARIA labels** for language selector and buttons
- ✅ **Keyboard navigation** for dropdown
- ✅ **Focus indicators** on interactive elements
- ✅ **Screen reader support** with proper labels
- ✅ **Document lang attribute** updates dynamically
- ✅ **Native language labels** (हिन्दी, मराठी) for clarity

## Performance

The translation system is optimized for performance:

- ✅ **Static imports** - No runtime translation loading
- ✅ **Small bundle size** - ~8KB for all three languages
- ✅ **No external dependencies** - Uses native Intl APIs
- ✅ **Client-side only** - No server rendering overhead
- ✅ **Memoized utilities** - Formatting functions cached per language

## Testing Checklist

When adding or updating translations:

- [ ] All three languages have matching keys
- [ ] TypeScript compilation passes (`npm run typecheck`)
- [ ] Lint passes (`npm run lint`)
- [ ] Build succeeds (`npm run build`)
- [ ] Hindi uses proper Devanagari script
- [ ] Marathi uses proper Devanagari script
- [ ] No hardcoded strings remain in translated components
- [ ] Language switching works without page reload
- [ ] Language preference persists after browser refresh
- [ ] All text fits in UI without overflow
- [ ] Dates and numbers format correctly for each locale

## Future Enhancements

Potential improvements for the i18n system:

- [ ] Add more languages (Gujarati, Punjabi, etc.)
- [ ] Implement pluralization rules
- [ ] Add gender-specific translations where needed
- [ ] Implement translation interpolation (variables in strings)
- [ ] Add RTL (right-to-left) language support
- [ ] Create translation management dashboard
- [ ] Add translation coverage reports
- [ ] Implement lazy-loading for large translation files

## Support

For questions or issues with the i18n system:

1. Check this README first
2. Review the TypeScript types in `src/i18n/types.ts`
3. Look at existing translated components for examples
4. Ensure you're using the `useTranslations()` hook correctly

## Resources

- [Intl.DateTimeFormat](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Intl/DateTimeFormat)
- [Intl.NumberFormat](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Intl/NumberFormat)
- [Intl.RelativeTimeFormat](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Intl/RelativeTimeFormat)
- [Hindi Unicode Chart](https://unicode.org/charts/PDF/U0900.pdf)
- [Marathi Language Resources](https://en.wikipedia.org/wiki/Marathi_language)
