import { Link } from 'wouter';

/** Any address the site doesn't have. The server answers these with a 404 status and noindex. */
export default function NotFound() {
  return <div className="gl-page">
    <header className="gl-hero">
      <div>
        <p className="gl-label">404</p>
        <h1 className="gl-title">Page not <span>found</span></h1>
        <p className="gl-lede">This page doesn&apos;t exist, or it moved. These are the pages most people come for:</p>
      </div>
    </header>
    <ul className="gl-sport-chips gl-notfound-links">
      <li><Link href="/touchdowns" className="gl-sport-chip"><b>Anytime TD picks</b><small>This week&apos;s board, ranked</small></Link></li>
      <li><Link href="/games" className="gl-sport-chip"><b>Game lines</b><small>Our projected score next to the sportsbook&apos;s</small></Link></li>
      <li><Link href="/performance" className="gl-sport-chip"><b>NFL record</b><small>Every pick graded in public</small></Link></li>
    </ul>
    <p className="gl-sport-empty"><Link href="/" className="gl-link">Back to the home page ›</Link></p>
  </div>;
}
