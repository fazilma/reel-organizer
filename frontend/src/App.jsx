import { useEffect, useState } from "react";

export default function App() {
  const [q, setQ] = useState("");
  const [results, setResults] = useState([]);
  const [recent, setRecent] = useState([]);
  const [stats, setStats] = useState(null);
  const [searched, setSearched] = useState(false);

  useEffect(() => {
    fetch("/api/stats").then((r) => r.json()).then(setStats);
    fetch("/api/reels?status=done&limit=20").then((r) => r.json()).then(setRecent);
  }, []);

  async function onSearch(e) {
    e.preventDefault();
    const r = await fetch(`/api/search?q=${encodeURIComponent(q)}`);
    setResults(await r.json());
    setSearched(true);
  }

  const cardStyle = {
    border: "1px solid #ddd", borderRadius: 8, padding: 12, marginBottom: 8,
  };

  return (
    <div style={{ maxWidth: 720, margin: "2rem auto", fontFamily: "system-ui" }}>
      <h1>Reel KB</h1>
      {stats && (
        <p style={{ color: "#666" }}>
          {stats.total} reels —{" "}
          {Object.entries(stats.counts).map(([s, n]) => `${s}: ${n}`).join(", ")}
        </p>
      )}
      <form onSubmit={onSearch}>
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search your saved reels…"
          style={{ width: "70%", padding: 8, fontSize: 16 }}
        />
        <button type="submit" style={{ padding: 8, marginLeft: 8 }}>Search</button>
      </form>

      {searched && (
        <section>
          <h2>Results ({results.length})</h2>
          {results.map((r) => (
            <div key={r.id} style={cardStyle}>
              <strong>{r.title}</strong> <em>({r.content_type})</em>
              <p>{r.one_line_summary}</p>
              <a href={r.instagram_url} target="_blank" rel="noreferrer">
                Open on Instagram ↗
              </a>
            </div>
          ))}
        </section>
      )}

      <section>
        <h2>Recently processed</h2>
        {recent.map((r) => (
          <div key={r.id} style={cardStyle}>
            <strong>@{r.creator_username ?? "unknown"}</strong> — {r.shortcode}
            <p>{(r.caption ?? "").slice(0, 140)}</p>
          </div>
        ))}
      </section>
    </div>
  );
}
