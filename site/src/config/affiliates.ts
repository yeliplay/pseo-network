/**
 * Central affiliate configuration — the ONLY file to edit to swap offers/links.
 * Replace each placeholder URL below with your live network link
 * (Impact, PartnerStack, Coursera, Amazon Associates, etc.).
 */

export const ENABLE_AFFILIATES = true;
export const AD_SLOT_PLACEHOLDERS = true; // render empty CLS-safe containers until AdSense is approved

export const DISCLOSURE_TEXT =
  "Advertiser Disclosure: Some links on this page are affiliate links. If you buy through them, " +
  "we may earn a commission at no extra cost to you. This helps us keep the data free.";

export interface Offer {
  id: string;
  title: string;
  subtitle: string;
  ctaText: string;
  url: string;
  badge?: string;
  disclosureText?: string;
}

export const OFFERS: Record<string, Offer[]> = {
  salary: [
    {
      id: "resume-tool",
      title: "Resume & LinkedIn Optimization",
      subtitle: "Get your resume past ATS screens and in front of hiring managers paying above-median wages.",
      ctaText: "Optimize My Resume",
      // TODO: Replace with live affiliate link (e.g. Rezi / Jobscan / Skillshare via Impact)
      url: "https://example.com/?ref=YOUR_ID&niche=salary&offer=resume-tool",
      badge: "Most popular",
      disclosureText: "Paid link — we may earn a commission.",
    },
    {
      id: "certification-course",
      title: "High-Paying Certification Courses",
      subtitle: "Certificate programs in high-demand skills — learn at your pace, verified credentials employers recognize.",
      ctaText: "Browse Top Courses",
      // TODO: Replace with live affiliate link (e.g. Coursera / edX via Impact)
      url: "https://example.com/?ref=YOUR_ID&niche=salary&offer=certification-course",
      disclosureText: "Paid link — we may earn a commission.",
    },
  ],
  places: [
    {
      id: "moving-quotes",
      title: "Moving Cost Calculator & Local Quotes",
      subtitle: "Compare licensed movers and get instant quotes for your move — free, no obligation.",
      ctaText: "Get Moving Quotes",
      // TODO: Replace with live affiliate link (e.g. moving network via Impact / PartnerStack)
      url: "https://example.com/?ref=YOUR_ID&niche=places&offer=moving-quotes",
      badge: "Free quotes",
      disclosureText: "Paid link — we may earn a commission.",
    },
    {
      id: "home-insurance",
      title: "Home & Renters Insurance Comparison",
      subtitle: "Compare local home and renters insurance rates in minutes and avoid overpaying.",
      ctaText: "Compare Insurance Rates",
      // TODO: Replace with live affiliate link (e.g. insurance marketplace via Impact)
      url: "https://example.com/?ref=YOUR_ID&niche=places&offer=home-insurance",
      disclosureText: "Paid link — we may earn a commission.",
    },
  ],
  "ev-chargers": [
    {
      id: "home-ev-charger",
      title: "Top-Rated Level 2 Home Chargers Compared",
      subtitle: "Charge overnight at home instead of waiting at public stations. Compare speed, cable length and price.",
      ctaText: "Compare Home Chargers",
      // TODO: Replace with live affiliate link (Amazon Associates tag YOUR_ID)
      url: "https://example.com/?ref=YOUR_ID&niche=ev-chargers&offer=home-ev-charger",
      badge: "Amazon best sellers",
      disclosureText: "Paid link — we may earn a commission.",
    },
  ],
};

/** `salary` is the data key; accept the `salaries` alias too. */
export function offersForNiche(niche: string): Offer[] {
  const key = niche === "salaries" ? "salary" : niche;
  return OFFERS[key] ?? [];
}

/** Append UTM click-tracking params (preserves any existing query string). */
export function withUtm(url: string, niche: string, slug: string): string {
  const sep = url.includes("?") ? "&" : "?";
  return (
    `${url}${sep}utm_source=pseo&utm_medium=cta` +
    `&utm_campaign=${encodeURIComponent(niche)}&utm_content=${encodeURIComponent(slug)}`
  );
}
