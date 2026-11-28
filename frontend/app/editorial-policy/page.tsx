import React from 'react'
import Link from 'next/link'
import type { Metadata } from 'next'
import PolicyPage, { policyStyle as s } from '@/components/news/PolicyPage'
import { getMarketingConfig } from '@/lib/marketing/config'
import { pageMetadata } from '@/lib/marketing/seo'
import { BRAND_NAME, TEAM } from '@/lib/brand'
import { POLICY_PATHS } from '@/lib/news/policies'

// The rules our news follows, published (owner 2026-11-28): Google credits the outlets we summarise unless it can see who stands
// behind our own reporting and how it is made. Every sentence here is something the newsroom does (backend modules/newsroom:
// the filter, the editor's score, the checks, the trackers' status rules; docs/plan/news-strategy.md). How we make money is said
// as the About page and the lead pages say it: agents and listing partners, never buyers, never for a story.

const PATH = POLICY_PATHS.editorial
const TITLE = `Editorial policy: how ${BRAND_NAME} reports Pune property news`
const DESCRIPTION = `What ${BRAND_NAME}'s newsroom covers, where its facts come from, how AI is used and checked, how we make money and what we never publish.`

export const metadata: Metadata = pageMetadata(getMarketingConfig(), { title: TITLE, description: DESCRIPTION, path: PATH })

export default function EditorialPolicyPage() {
  return (
    <PolicyPage cfg={getMarketingConfig()} path={PATH} title="Editorial policy" crumb="Editorial policy" testId="editorial-policy"
      lead={<p>{BRAND_NAME}&apos;s news is written by the {TEAM} in Pune for people buying a home in the city. This page says what we cover,
        where our facts come from, how we use AI, how we make money and what we never publish.</p>}>

      <section aria-labelledby="cover-title" className="mt-10">
        <h2 id="cover-title" className={s.h2}>What we cover</h2>
        <p className={s.p}>
          Pune homes and the things around them that change a buyer&apos;s decision: projects registered with MahaRERA, roads, metro,
          water, hospitals, the airport, and the rules and rates that change what a home costs (home loan rates, stamp duty, the ready
          reckoner, MahaRERA rules, property tax). We do not cover crime, weather or politics, and we do not give general money advice.
        </p>
        <p className={s.p}>We publish four kinds of story, and each says which it is at the top:</p>
        <ul className={s.ul}>
          <li><b>Reports</b>: our summary, in our own words, of a report by another outlet, which we name and link.</li>
          <li><b>Analysis</b>: another outlet&apos;s report with facts we added and checked ourselves, in a box marked &ldquo;Avasetu checked&rdquo;.</li>
          <li><b>From our records</b>: our own reporting from the MahaRERA register and official documents, with the records listed.</li>
          <li><b>Weekly digest</b>: a round-up of the week, each entry with its source.</li>
        </ul>
        <p className={s.p}>
          Things that keep changing, like the Ring Road or a metro line, have a <Link href="/news/track" className={s.a}>tracker page</Link> with
          where each one stands today and the dated reports behind it.
        </p>
      </section>

      <section aria-labelledby="sources-title" className="mt-10">
        <h2 id="sources-title" className={s.h2}>Where our facts come from</h2>
        <ul className={s.ul}>
          <li><b>The MahaRERA register</b> for every project: registration, the possession date filed and every change to it, homes and homes booked.</li>
          <li><b>Official documents</b> from PMC, PMRDA, MahaMetro and other public bodies: notices, plans and tenders.</li>
          <li><b>Google Maps</b> for drive times and distances, measured from a project&apos;s own map pin.</li>
          <li><b>Property portal listings</b> for asked rent, always given as a range with the number of listings it comes from.</li>
          <li><b>Other news outlets</b>, always credited by name with a link to their report. We never copy their words.</li>
        </ul>
        <p className={s.p}>Every story shows the date its facts are true from. <Link href={POLICY_PATHS.howWeCheck} className={s.a}>How we check each kind of fact</Link>.</p>
      </section>

      <section aria-labelledby="ai-title" className="mt-10">
        <h2 id="ai-title" className={s.h2}>How we use AI</h2>
        <ul className={s.ul}>
          <li><b>Rules come first.</b> Which reports we read, which topics we cover and which we never cover are fixed rules written by our team, not a model&apos;s choice.</li>
          <li><b>A model may write sentences only from facts we have checked</b>, and it is told to add nothing of its own.</li>
          <li><b>Every number, date and name in a draft is checked against its source</b> by code before it can go out. A draft that adds a figure, copies another outlet&apos;s words, predicts prices or praises a project is refused.</li>
          <li><b>When the model fails, we fall back to fixed wording</b> built from the checked facts, or we publish nothing.</li>
          <li><b>No AI publishes on its own judgement.</b> A story goes out only when it passes the rules and checks above. A tracker that says a road, line or hospital has opened waits for a person to confirm it.</li>
        </ul>
      </section>

      <section aria-labelledby="independence" className="mt-10">
        <h2 id="independence" className={s.h2}>How we make money, and why it does not decide the news</h2>
        <p className={s.p}>
          {BRAND_NAME} is a business. It makes its money from property agents and listing partners, never from buyers: agents use our tools
          (their own page, listings and posts), list homes on the site, and may be passed a buyer who asked through the site and agreed to be
          called. Joining is free for agents today; we plan to charge agents for the tools later.
        </p>
        <ul className={s.ul}>
          <li>No agent, builder or listing partner pays for a story, sees one before it is published, or can change or remove one.</li>
          <li>A story about a project an agent lists here is written by the same rules as any other, and nothing in a story says who sells it.</li>
          <li>We do not take money to move a project up our lists either. <Link href="/about#how-we-rank" className={s.a}>How the lists are ranked</Link>.</li>
        </ul>
      </section>

      <section aria-labelledby="never-title" className="mt-10">
        <h2 id="never-title" className={s.h2}>What we never do</h2>
        <ul className={s.ul}>
          <li>Publish paid or sponsored news, or a builder&apos;s press release as our story.</li>
          <li>Describe an area by the religion, caste or community of the people who live there.</li>
          <li>Give school fees or rate schools. We name schools only from official board lists.</li>
          <li>Say &ldquo;guaranteed returns&rdquo;, predict prices, or call a project &ldquo;the best&rdquo;.</li>
          <li>Praise or criticise a builder. We report what the records say.</li>
          <li>Say something is open or running because it was approved: we say which one it is.</li>
        </ul>
      </section>

      <section aria-labelledby="byline-title" className="mt-10">
        <h2 id="byline-title" className={s.h2}>Who signs our stories</h2>
        <p className={s.p}>
          Every story is signed by the {TEAM}, which answers for it as a whole. <Link href={POLICY_PATHS.masthead} className={s.a}>About our newsroom</Link>.
          When we get something wrong we correct it and say so on the story. <Link href={POLICY_PATHS.corrections} className={s.a}>Our corrections policy</Link>.
        </p>
      </section>
    </PolicyPage>
  )
}
