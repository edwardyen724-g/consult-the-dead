import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

const getPublicAgonByShareIdMock = vi.hoisted(() => vi.fn());
const notFoundMock = vi.hoisted(() => vi.fn(() => {
  throw new Error("NOT_FOUND");
}));

vi.mock("next/navigation", () => ({
  notFound: notFoundMock,
}));

vi.mock("next/link", () => ({
  default: ({
    href,
    children,
    ...props
  }: {
    href: string;
    children: React.ReactNode;
    [key: string]: unknown;
  }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

vi.mock("@/lib/db/client", () => ({
  db: {
    getPublicAgonByShareId: getPublicAgonByShareIdMock,
  },
}));

vi.mock("@/components/ShareCtaStrip", () => ({
  ShareCtaStyles: () => null,
  ShareCtaStrip: ({ variant }: { variant: string }) => (
    <div data-testid={`cta-${variant}`} />
  ),
}));

import {
  default as PublicAgonPage,
  generateMetadata,
} from "./page";
import { buildShareDescription } from "./lib";
import {
  SHARE_CTA_BUTTON_LABEL,
  SHARE_CTA_SUBLINE,
} from "@/lib/share-cta-link";

describe("Agora public share metadata", () => {
  it("emits canonical social metadata and explicit indexability for a random-ID share", async () => {
    // Random-style share ID (matches looksLikeShareId — lowercase
    // a-z/2-9 only, no hyphens). These are the public-shareable surface
    // and remain indexable.
    getPublicAgonByShareIdMock.mockResolvedValueOnce({
      share_id: "yez2eewryy",
      topic: "Should a founder ship faster or research longer?",
    });

    const metadata = await generateMetadata({
      params: Promise.resolve({ id: "yez2eewryy" }),
      searchParams: Promise.resolve({}),
    });

    expect(metadata).toMatchObject({
      title: "Agon: Should a founder ship faster or research longer?",
      description: buildShareDescription(
        "Should a founder ship faster or research longer?",
      ),
      alternates: {
        canonical: "https://www.consultthedead.com/agora/a/yez2eewryy",
      },
      robots: { index: true, follow: true },
      openGraph: {
        title: "Agon: Should a founder ship faster or research longer?",
        description: buildShareDescription(
          "Should a founder ship faster or research longer?",
        ),
        url: "https://www.consultthedead.com/agora/a/yez2eewryy",
        type: "article",
        siteName: "Consult The Dead",
        images: [
          "https://www.consultthedead.com/agora/a/yez2eewryy/opengraph-image",
        ],
      },
      twitter: {
        card: "summary_large_image",
        title: "Agon: Should a founder ship faster or research longer?",
        description: buildShareDescription(
          "Should a founder ship faster or research longer?",
        ),
        images: [
          "https://www.consultthedead.com/agora/a/yez2eewryy/opengraph-image",
        ],
      },
    });
  });

  it("emits noindex,nofollow for named/personalized slugs (e.g. /agora/a/harry-brodsky)", async () => {
    // Named slugs were generated as outreach landing pages for specific
    // real people and must not appear in search results. Pages still
    // resolve (returns the same shape) so direct links from cold
    // emails still work — only the robots field changes.
    getPublicAgonByShareIdMock.mockResolvedValueOnce({
      share_id: "harry-brodsky",
      topic: "We pivoted from a niche market to a wider audience.",
    });

    const metadata = await generateMetadata({
      params: Promise.resolve({ id: "harry-brodsky" }),
      searchParams: Promise.resolve({}),
    });

    expect(metadata.robots).toEqual({ index: false, follow: false });
    // All other social metadata still emits — we want OG/Twitter cards
    // to render correctly if the URL is shared, just not indexed.
    expect(metadata).toMatchObject({
      title: "Agon: We pivoted from a niche market to a wider audience.",
      alternates: {
        canonical: "https://www.consultthedead.com/agora/a/harry-brodsky",
      },
      openGraph: {
        url: "https://www.consultthedead.com/agora/a/harry-brodsky",
      },
    });
  });

  it("falls back to a noindex not-found contract when the share cannot be resolved", async () => {
    getPublicAgonByShareIdMock.mockResolvedValueOnce(null);

    const metadata = await generateMetadata({
      params: Promise.resolve({ id: "missing-share" }),
      searchParams: Promise.resolve({}),
    });

    expect(metadata).toEqual({
      title: "Agon not found · Consult The Dead",
      robots: { index: false, follow: false },
    });
  });

  it("truncates long topics and preserves the canonical preview contract", async () => {
    getPublicAgonByShareIdMock.mockResolvedValueOnce({
      share_id: "share-2",
      topic:
        "This is a deliberately long topic string that pushes the title past the truncation boundary so the ellipsis branch stays covered in CI.",
    });

    const metadata = await generateMetadata({
      params: Promise.resolve({ id: "share-2" }),
      searchParams: Promise.resolve({}),
    });

    expect(String(metadata.title)).toContain("Agon: This is a deliberately long topic string");
    expect(String(metadata.title)).toContain("…");
  });

  it("falls back to noindex metadata when the agon lookup throws", async () => {
    getPublicAgonByShareIdMock.mockRejectedValueOnce(new Error("boom"));

    const metadata = await generateMetadata({
      params: Promise.resolve({ id: "boom-share" }),
      searchParams: Promise.resolve({}),
    });

    expect(metadata).toEqual({
      title: "Agon not found · Consult The Dead",
      robots: { index: false, follow: false },
    });
  });
});

describe("Agora public share page", () => {
  it("renders the full public share surface for a resolved agon", async () => {
    getPublicAgonByShareIdMock.mockResolvedValueOnce({
      share_id: "share-1",
      topic: "Should a founder ship faster or research longer?",
      mind_slugs: ["isaac-newton", "marie-curie"],
      rounds: 2,
      turns: [
        {
          mindSlug: "isaac-newton",
          mindName: "Isaac Newton",
          round: 1,
          text: "Measure the tradeoff.",
        },
        {
          mindSlug: "marie-curie",
          mindName: "Marie Curie",
          round: 1,
          text: "Collect more evidence.",
        },
      ],
      consensus: {
        points: "Research helps if the decision is irreversible.",
        tensions: "Speed still matters.",
        action: "Set a short decision deadline.",
        steps: ["List the missing facts.", "Decide by Friday."],
        risks: "Analysis paralysis.",
      },
      research: JSON.stringify({
        summary: "Brief research summary.",
        sources: [{ title: "Source A", url: "https://example.com/a" }],
      }),
    });

    const html = renderToStaticMarkup(
      await PublicAgonPage({
        params: Promise.resolve({ id: "share-1" }),
        searchParams: Promise.resolve({}),
      }),
    );

    expect(html).toContain("The Agora · Public Transcript");
    expect(html).toContain("Read-only transcript");
    expect(html).toContain("Liked the verdict? Begin your own agon.");
    expect(html).toContain("This public transcript is read-only.");
    expect(html).toContain("The Question");
    expect(html).toContain("Council");
    expect(html).toContain("Research Brief");
    expect(html).toContain("Source A");
    expect(html).toContain("Council Consensus");
    expect(html).toContain("Generated by");
    // CTA always carries share-loop UTM attribution — cold visitors with no
    // incoming UTMs still land on /agora with full attribution, per
    // GOAL_FOUNDER.md "every shared link is an acquisition unit".
    expect(html).toContain(
      'href="/agora?utm_source=share&amp;utm_campaign=agon_share&amp;utm_content=share-1"',
    );
    expect(html).toContain('data-cta="share-page-begin-your-own-agon"');
    // CTA text aligns with the founder directive ("begin your own agon" family)
    expect(html).toContain(SHARE_CTA_BUTTON_LABEL);
    expect(html).toContain(SHARE_CTA_SUBLINE);
    expect(html).not.toContain("Start a new consultation →");
    expect(html).toContain("Share this agon");
    expect(html).toContain("Consult The Dead — The Agora");
    expect(html).toContain("Measure the tradeoff.");
    expect(html).toContain("Set a short decision deadline.");
  });

  it("renders the highlight insight pull-quote when consensus has a usable action", async () => {
    getPublicAgonByShareIdMock.mockResolvedValueOnce({
      share_id: "share-highlight",
      topic: "How should we prioritize our backlog?",
      mind_slugs: ["sun-tzu"],
      rounds: 1,
      turns: [],
      consensus: {
        points: "Focus on the highest-leverage item first.",
        tensions: "Short-term pressure conflicts with long-term strategy.",
        action: "Rank items by impact-to-effort ratio and cut everything below the fold.",
        steps: [],
        risks: "Tunnel vision risk.",
      },
      research: null,
    });

    const html = renderToStaticMarkup(
      await PublicAgonPage({
        params: Promise.resolve({ id: "share-highlight" }),
        searchParams: Promise.resolve({}),
      }),
    );

    expect(html).toContain("Recommended action");
    expect(html).toContain("Rank items by impact-to-effort ratio");
  });

  it("omits the highlight pull-quote when consensus is null", async () => {
    getPublicAgonByShareIdMock.mockResolvedValueOnce({
      share_id: "share-no-consensus",
      topic: "No consensus agon",
      mind_slugs: ["sun-tzu"],
      rounds: 1,
      turns: [],
      consensus: null,
      research: null,
    });

    const html = renderToStaticMarkup(
      await PublicAgonPage({
        params: Promise.resolve({ id: "share-no-consensus" }),
        searchParams: Promise.resolve({}),
      }),
    );

    expect(html).not.toContain("Recommended action");
  });

  it("renders the share-this-agon link pointing to the canonical share URL", async () => {
    getPublicAgonByShareIdMock.mockResolvedValueOnce({
      share_id: "share-abc123",
      topic: "Test share URL",
      mind_slugs: ["sun-tzu"],
      rounds: 1,
      turns: [],
      consensus: null,
      research: null,
    });

    const html = renderToStaticMarkup(
      await PublicAgonPage({
        params: Promise.resolve({ id: "share-abc123" }),
        searchParams: Promise.resolve({}),
      }),
    );

    expect(html).toContain('href="https://www.consultthedead.com/agora/a/share-abc123"');
    expect(html).toContain("Share this agon");
  });

  it("renders fallback mind metadata for stale slugs without crashing", async () => {
    getPublicAgonByShareIdMock.mockResolvedValueOnce({
      share_id: "share-3",
      topic: "Should a founder ship faster or research longer?",
      mind_slugs: ["unknown-mind"],
      turns: [],
      rounds: 0,
      consensus: null,
      research: null,
    });

    const html = renderToStaticMarkup(
      await PublicAgonPage({
        params: Promise.resolve({ id: "share-3" }),
        searchParams: Promise.resolve({}),
      }),
    );

    expect(html).toContain("Unknown Mind");
  });

  it("raises the route notFound signal when the share is missing", async () => {
    getPublicAgonByShareIdMock.mockResolvedValueOnce(null);

    await expect(
      PublicAgonPage({
        params: Promise.resolve({ id: "missing-share" }),
        searchParams: Promise.resolve({}),
      }),
    ).rejects.toThrow("NOT_FOUND");
    expect(notFoundMock).toHaveBeenCalled();
  });
});
