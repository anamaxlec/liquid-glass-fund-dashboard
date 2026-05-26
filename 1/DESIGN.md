---
name: Glacial Glass
colors:
  surface: '#f7f9fb'
  surface-dim: '#d8dadc'
  surface-bright: '#f7f9fb'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#f2f4f6'
  surface-container: '#eceef0'
  surface-container-high: '#e6e8ea'
  surface-container-highest: '#e0e3e5'
  on-surface: '#191c1e'
  on-surface-variant: '#3d494d'
  inverse-surface: '#2d3133'
  inverse-on-surface: '#eff1f3'
  outline: '#6d797e'
  outline-variant: '#bcc9ce'
  surface-tint: '#00677d'
  primary: '#00677d'
  on-primary: '#ffffff'
  primary-container: '#00b4d8'
  on-primary-container: '#00414f'
  inverse-primary: '#4cd6fb'
  secondary: '#505f76'
  on-secondary: '#ffffff'
  secondary-container: '#d0e1fb'
  on-secondary-container: '#54647a'
  tertiary: '#565e74'
  on-tertiary: '#ffffff'
  tertiary-container: '#9da5be'
  on-tertiary-container: '#333b4f'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#b3ebff'
  primary-fixed-dim: '#4cd6fb'
  on-primary-fixed: '#001f27'
  on-primary-fixed-variant: '#004e5f'
  secondary-fixed: '#d3e4fe'
  secondary-fixed-dim: '#b7c8e1'
  on-secondary-fixed: '#0b1c30'
  on-secondary-fixed-variant: '#38485d'
  tertiary-fixed: '#dae2fd'
  tertiary-fixed-dim: '#bec6e0'
  on-tertiary-fixed: '#131b2e'
  on-tertiary-fixed-variant: '#3f465c'
  background: '#f7f9fb'
  on-background: '#191c1e'
  surface-variant: '#e0e3e5'
typography:
  display-lg:
    fontFamily: Hanken Grotesk
    fontSize: 48px
    fontWeight: '700'
    lineHeight: 56px
    letterSpacing: -0.02em
  headline-lg:
    fontFamily: Hanken Grotesk
    fontSize: 32px
    fontWeight: '600'
    lineHeight: 40px
    letterSpacing: -0.01em
  headline-lg-mobile:
    fontFamily: Hanken Grotesk
    fontSize: 24px
    fontWeight: '600'
    lineHeight: 32px
  title-md:
    fontFamily: Hanken Grotesk
    fontSize: 20px
    fontWeight: '500'
    lineHeight: 28px
  body-lg:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 24px
  body-sm:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 20px
  label-md:
    fontFamily: JetBrains Mono
    fontSize: 12px
    fontWeight: '500'
    lineHeight: 16px
    letterSpacing: 0.05em
  label-sm:
    fontFamily: JetBrains Mono
    fontSize: 10px
    fontWeight: '500'
    lineHeight: 14px
rounded:
  sm: 0.125rem
  DEFAULT: 0.25rem
  md: 0.375rem
  lg: 0.5rem
  xl: 0.75rem
  full: 9999px
spacing:
  base: 4px
  xs: 4px
  sm: 8px
  md: 16px
  lg: 24px
  xl: 40px
  container-max: 1440px
  gutter: 24px
  margin-mobile: 16px
  margin-desktop: 48px
---

## Brand & Style

The design system embodies "Glacial Glass"—a high-clarity, institutional-grade financial interface. It transitions the depth of liquid aesthetics into a light, airy environment that emphasizes transparency, precision, and trust. The target audience includes high-net-worth individuals and institutional analysts who require dense information delivered with premium aesthetics.

The visual style is a refined **Glassmorphism** mixed with **Corporate Modernism**. It leverages multi-layered backdrop blurs to create a sense of physical depth without the weight of traditional shadows. The emotional response is one of "calm authority"—the UI should feel like looking through polished ice: crisp, cold, and impeccably clear.

## Colors

The palette is anchored by a soft off-white surface (#F8FAFC) to reduce eye strain while maintaining a clinical, clean feel. The primary accent is a vibrant Cyan, adjusted to #00B4D8 for better legibility and contrast against light surfaces while retaining its "liquid" energy. 

Secondary colors use slate tones to provide professional grounding, while the tertiary dark navy is reserved for high-contrast text and critical iconography. Glass surfaces utilize a semi-transparent white (60% opacity) to allow background hints to bleed through, reinforcing the glacial theme.

## Typography

This design system utilizes a tiered typographic approach to balance modern flair with institutional legibility. **Hanken Grotesk** is used for headlines to provide a sharp, contemporary edge. **Inter** handles the bulk of data and body text for its neutral, systematic clarity. **JetBrains Mono** is strategically employed for labels, ticker symbols, and numerical data to evoke a technical, precise financial character.

Tighten letter-spacing on larger displays to maintain a premium feel. For data-heavy tables, ensure tabular lining figures are enabled to keep columns of numbers perfectly aligned.

## Layout & Spacing

The layout follows a **Fixed Grid** philosophy on desktop to maintain the "institutional dashboard" feel, transitioning to a fluid model for mobile devices. A strict 8px spacing scale is enforced to ensure mathematical harmony across the interface.

On Desktop, a 12-column grid is used with generous 24px gutters to allow the glassmorphic cards room to "breathe" and prevent the blur effects from feeling cluttered. On Mobile, margins are reduced to 16px, and complex data tables should reflow into card-based list views. Large containers should be centered with a maximum width of 1440px to prevent excessive line lengths on ultra-wide monitors.

## Elevation & Depth

Depth is achieved through **Glassmorphism** and tonal stacking rather than traditional drop shadows. 
- **Layer 0 (Background):** Solid #F8FAFC.
- **Layer 1 (Cards):** 60% white fill with a 12px `backdrop-filter: blur()`. A 1px solid border using a silver-tinted white (rgba 255,255,255,0.8) provides a "sharp edge" effect.
- **Layer 2 (Modals/Popovers):** 80% white fill with 24px blur and a subtle, ultra-diffused light-blue shadow (rgba 0,180,216, 0.05) to suggest floating above the surface.

Avoid using black or heavy gray shadows; instead, use low-opacity versions of the primary or secondary colors to maintain the "glacial" temperature.

## Shapes

The design system adopts a **Soft** shape language. Standard components utilize a 0.25rem (4px) corner radius to maintain a professional, structured appearance. Larger containers and glass cards use 0.5rem (8px) to soften the aesthetic just enough to feel modern without losing the "institutional" rigor. Pills are used exclusively for status indicators (tags/chips) to distinguish them from interactive buttons.

## Components

- **Buttons:** Primary buttons use a solid Cyan gradient (top-down) with white text. Secondary buttons are "ghost" style with a 1px silver border and primary-colored text.
- **Glass Cards:** Must feature the white/silver 1px border. Inner padding should be a minimum of 24px (lg spacing) to emphasize the airy feel.
- **Input Fields:** Use a subtle inset shadow to suggest a "carved" look into the glacial surface. The focus state uses a 2px Cyan outer glow.
- **Chips/Status:** Use high-contrast backgrounds (e.g., soft mint for "Success", soft rose for "Risk") with dark-toned text for maximum accessibility.
- **Lists:** Data rows should be separated by ultra-fine 0.5px silver lines. Hover states involve a slight increase in the backdrop-blur intensity rather than a color change.
- **Data Visualization:** Use the primary Cyan for growth and a muted Slate for historical baselines. Charts should sit on a glass card to pop against the off-white background.