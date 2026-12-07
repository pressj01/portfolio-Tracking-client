import React from 'react'

// Plain-language guide to the Macro Pulse yield-curve charts and to curve
// inversion. Shown in the tab's collapsible "What these curves mean" panel and
// on the Help page, so the two never drift apart.

const h = { color: 'var(--accent-2)', margin: '0.9rem 0 0.3rem', fontSize: '0.95rem' }
const ul = { paddingLeft: '1.3rem', margin: '0.2rem 0 0.5rem' }

function Swatch({ color, dash }) {
  return (
    <svg width="28" height="8" style={{ verticalAlign: 'middle', marginRight: 6 }} aria-hidden="true">
      <line x1="0" y1="4" x2="28" y2="4" stroke={color} strokeWidth={dash ? 1.8 : 2.6} strokeDasharray={dash || undefined} />
    </svg>
  )
}

export default function YieldCurveExplainer() {
  return (
    <div style={{ lineHeight: 1.6 }}>
      <h4 style={h}>What the yield curve is</h4>
      <p style={{ margin: '0 0 0.4rem' }}>
        The US government borrows for different lengths of time, from 3 months to 30 years. The <strong>yield</strong> is the annual
        interest rate investors earn for lending to it for that long. Plot the yields from shortest to longest maturity and join the dots:
        that line is the <strong>yield curve</strong>. The figures are the Treasury constant-maturity yields published on FRED
        (DGS3MO, DGS2, DGS5, DGS10, DGS30), one business day behind the market.
      </p>
      <p style={{ margin: '0 0 0.4rem' }}>
        Normally the curve slopes <strong>up</strong>: lenders want extra yield to tie money up for longer, because more can go wrong
        (inflation, rate rises, the need to sell early). Short yields mostly follow the Federal Reserve&apos;s policy rate; long yields
        reflect where investors expect rates and inflation to average over many years, plus that extra reward for waiting.
      </p>

      <h4 style={h}>The curve chart - one line per date</h4>
      <ul style={ul}>
        <li><Swatch color="#ffffff" /><strong>Now – all maturities (date)</strong> - each maturity&apos;s yield on the latest published day. The numbers above the dots are those yields.</li>
        <li><Swatch color="#5c8fd6" dash="6 4" /><strong>13 weeks ago – all maturities (date)</strong> - the same five yields one quarter earlier.</li>
        <li><Swatch color="#90a4ae" dash="2 3" /><strong>1 year ago – all maturities (date)</strong> - the same five yields a year earlier.</li>
      </ul>
      <div style={{ margin: '0 0 0.5rem', padding: '6px 10px', borderLeft: '3px solid var(--accent)', background: 'rgba(128,128,128,0.08)', borderRadius: 4 }}>
        <strong>Each line is a whole curve, not one bond.</strong> &quot;Now – all maturities&quot; is not the 10-year bond: it joins five separate
        Treasury yields from the same day - the 3-month, 2-year, 5-year, 10-year and 30-year. The 10-year bond is the single
        dot above &quot;10-year&quot; on the horizontal axis (it is also listed on its own in the yields table). For example, a
        &quot;Now&quot; line reading 4.34, 4.86, 4.92, 5.08, 5.42 means the 3-month bill yields 4.34%, the 2-year 4.86%, the
        5-year 4.92%, the 10-year 5.08% and the 30-year 5.42%, all on that date. The two older lines show the same five
        maturities on earlier dates, so comparing lines at one maturity shows how that bond&apos;s yield has moved.
      </div>
      <p style={{ margin: '0 0 0.4rem' }}>
        The horizontal axis is <strong>maturity</strong> (how long until the bond is repaid); the vertical axis is the <strong>yield in percent per year</strong>.
        When the white line sits above the older lines, borrowing has become more expensive across the board. When its <em>shape</em> changes - the
        right end rising or falling more than the left - the market&apos;s view of the future has shifted, not just the level of rates.
      </p>

      <h4 style={h}>The curve slope chart - one line per spread</h4>
      <ul style={ul}>
        <li><Swatch color="#b39ddb" /><strong>10-year minus 2-year yield (2s10s)</strong> - the 10-year yield minus the 2-year yield, each week, in basis points (100 bp = 1 percentage point). The spread most quoted in the news.</li>
        <li><Swatch color="#42a5f5" /><strong>10-year minus 3-month yield (3m10y)</strong> - the 10-year yield minus the 3-month bill yield. Closest to the Fed&apos;s current policy rate; the New York Fed uses this spread in its recession-probability model.</li>
        <li><Swatch color="#ef5350" dash="5 4" /><strong>Zero line</strong> - above it the curve slopes up (normal); below it the curve is <strong>inverted</strong>.</li>
      </ul>
      <p style={{ margin: '0 0 0.4rem' }}>
        Use the 1y / 5y / 10y / 20y buttons to change how much history is shown. The table beside it labels the latest spread
        <em> Inverted</em> (below 0), <em>Flat</em> (0-50 bp), <em>Normal</em> (50-200 bp) or <em>Steep</em> (above 200 bp).
      </p>

      <h4 style={h}>Four ways the curve moves</h4>
      <ul style={ul}>
        <li><strong>Bear flattener</strong> - yields rise, short ones most. Typical when markets expect the Fed to keep raising or holding rates high.</li>
        <li><strong>Bull flattener</strong> - yields fall, long ones most. Often a flight to safety or expectations of weaker growth and inflation ahead.</li>
        <li><strong>Bear steepener</strong> - yields rise, long ones most. Investors want more for lending long: worries about inflation, deficits or bond supply (a rising term premium).</li>
        <li><strong>Bull steepener</strong> - yields fall, short ones most. Usually the market pricing Fed rate cuts, often as the economy weakens.</li>
      </ul>
      <p style={{ margin: '0 0 0.4rem' }}>&quot;Bear&quot; and &quot;bull&quot; refer to bond prices: prices fall when yields rise.</p>

      <h4 style={h}>Why an inverted curve matters</h4>
      <p style={{ margin: '0 0 0.4rem' }}>
        An <strong>inverted</strong> curve means short-term yields are <em>higher</em> than long-term ones - lending for 3 months pays more than lending for 10 years.
        That only happens when markets expect short rates to <strong>fall</strong> in future, usually because the Fed is holding rates high enough to slow the
        economy and investors expect it to have to cut later.
      </p>
      <ul style={ul}>
        <li><strong>Track record:</strong> since the late 1960s every US recession has been preceded by an inverted curve, with one false alarm in the mid-1960s. That is why it is the best-known recession warning.</li>
        <li><strong>It is a warning, not a timer:</strong> recessions have typically started 6 to 24 months after the curve first inverted, and often after it has already turned positive again - the re-steepening usually comes as the Fed starts cutting. The 2s10s inversion of 2022-2024, the longest on record, was not followed by a recession in the two years after it began.</li>
        <li><strong>Why it can bite:</strong> banks tend to borrow short and lend long, so an inverted curve squeezes their lending margin and can tighten credit. It also signals the market thinks policy is restrictive.</li>
        <li><strong>Why it can mislead:</strong> central-bank bond buying, foreign demand for long Treasuries and a low <em>term premium</em> can push long yields down for reasons unrelated to recession risk. Read it alongside the other signals on this page.</li>
      </ul>

      <h4 style={h}>Under the surface</h4>
      <ul style={ul}>
        <li><strong>10-year real yield</strong> - the yield on inflation-protected Treasuries (TIPS): what lenders earn after inflation. High real yields make borrowing genuinely expensive and weigh on long-duration assets.</li>
        <li><strong>10-year term premium</strong> - the extra yield investors demand for holding a 10-year bond instead of rolling 3-month bills for ten years (Kim-Wright estimate from the Federal Reserve Board). A rising term premium steepens the curve without any change in rate expectations.</li>
        <li><strong>MOVE index</strong> - expected volatility of Treasury yields, the bond market&apos;s equivalent of the VIX. High readings mean rates are moving unpredictably.</li>
      </ul>
      <p style={{ margin: '0.4rem 0 0', fontSize: '0.85em', color: 'var(--text-dim)' }}>
        Context only - the curve does not vote in the Risk Consensus and is not a recommendation to buy, sell or reposition anything.
      </p>
    </div>
  )
}
