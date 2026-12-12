import Link from "next/link";
import { ArrowUpRightIcon } from "@phosphor-icons/react/ssr";
import { displayValue } from "@/lib/intelligence-values";

export function ToolHeader({ title, description, demo, label }) {
  return <header className="page-intro"><div><p className="eyebrow">{label ?? "BREAKOUT INTELLIGENCE"}</p><h1>{title}</h1><p>{description}</p></div>
    {demo && <span className="demo-label"><i /> Simulated data</span>}
  </header>;
}

function ModuleState({ status, empty = "No data returned." }) {
  return <p className="empty">{status === "error" ? "This data could not be loaded." : status === "unavailable" ? "This API endpoint is not available yet." : empty}</p>;
}

export function Notes({ rows, status }) {
  if (!rows.length) return <ModuleState status={status} />;
  return <ul className="analysis-list">{rows.map((entry, index) => (
    <li key={entry.title + index}><strong>{entry.title}</strong>{entry.flag && <span className="stage">{entry.flag}</span>}
      {entry.detail && <p>{entry.detail}</p>}{entry.limitation && <small>{entry.limitation}</small>}
    </li>
  ))}</ul>;
}

function ArtistLink({ row }) {
  return <Link className="text-link" href={`/discover/${encodeURIComponent(row.id)}`}>{row.name}<ArrowUpRightIcon size={14} /></Link>;
}

function Table({ headers, children }) {
  return <div className="tool-table" tabIndex={0}><table><thead><tr>{headers.map((header) => <th key={header} scope="col">{header}</th>)}</tr></thead><tbody>{children}</tbody></table></div>;
}

export function Rankings({ data, demo }) {
  return <>
    <ToolHeader title="Artist rankings" description="Explore standout artists by breakout score and momentum. Breakout score is a descriptive heuristic." demo={demo} />
    <div className="tools-stack">
      {[["breakout", "Breakout potential"], ["momentum", "Momentum"]].map(([key, title]) => {
        const { rows, status } = data[key];
        return <section className="panel" key={key}><h2>{title}</h2>
          {!!rows.length ? <Table headers={["Rank", "Artist", "Genre", "Score", "As of", "Window"]}>{rows.map((row) => (
            <tr key={row.id}><td>{displayValue(row.rank)}</td><td><ArtistLink row={row} /></td><td>{displayValue(row.genre)}</td>
              <td><strong>{displayValue(row.rankingScore)}</strong></td><td>{displayValue(row.as_of)}</td><td>{displayValue(row.window, " days")}</td></tr>
          ))}</Table> : <ModuleState status={status} />}
        </section>;
      })}
      {!!data.definitions.rows?.length && <section className="panel"><h2>Scoring definitions</h2><Notes {...data.definitions} /></section>}
    </div>
  </>;
}

export function Market({ data, demo }) {
  return <>
    <ToolHeader title="Market opportunities" description="Explore genre momentum and opportunities. Market analysis is synthetic until validated against real-world data." demo={demo} />
    <div className="tools-stack">
      {[["genres", "Genre momentum"], ["trends", "Trend overview"]].map(([id, title]) => (
        <section className="panel" key={id}><h2>{title}</h2>
          {data[id].rows.length ? <Table headers={["Genre", "Stage", "Momentum", "Acceleration", "Saturation risk"]}>{data[id].rows.map((row) => (
            <tr key={row.id}><td>{row.genre}</td><td>{displayValue(row.stage)}</td><td>{displayValue(row.momentum)}</td><td>{displayValue(row.acceleration)}</td><td>{displayValue(row.saturation_risk)}</td></tr>
          ))}</Table> : <ModuleState status={data[id].status} />}
        </section>
      ))}
      <section className="panel"><h2>Opportunities</h2><Notes {...data.opportunities} /></section>
    </div>
  </>;
}

function ChooseArtist({ artists, action, selected }) {
  return <form action={action} className="panel tool-form">
    <label htmlFor="tool-artist">Select an artist</label>
    <select name="artist" id="tool-artist" required defaultValue={selected ?? ""}>
      <option value="" disabled>Choose an artist</option>
      {artists.map(({ id, name }) => <option value={id} key={id}>{name}</option>)}
    </select>
    <button className="primary-button" type="submit">Show data</button>
  </form>;
}

export function Compare({ artists, selected, rows, demo }) {
  const ready = rows.length >= 2 && rows.length === selected.length;
  const sameWindow = demo || (ready && rows[0].as_of != null && rows[0].window != null
    && rows.every((artist) => artist.as_of === rows[0].as_of && artist.window === rows[0].window));
  const metrics = [
    ["Breakout score", (row) => row.breakout_score], ["Momentum", (row) => row.metrics.momentum],
    ["Acceleration", (row) => row.metrics.acceleration], ["Consistency", (row) => row.metrics.consistency],
  ];
  return <>
    <ToolHeader title="Compare artists" description="Compare two to five artists over the same analysis window." demo={demo} />
    <form action="/compare" className="panel tool-form tool-form--wide">
      {Array.from({ length: 5 }, (_, index) => (
        <label key={index}>Artist {index + 1}<select name="artist" defaultValue={selected[index] ?? ""} required={index < 2}>
          <option value="">Select an artist</option>{artists.map(({ id, name }) => <option value={id} key={id}>{name}</option>)}
        </select></label>
      ))}
      <button className="primary-button" type="submit">Compare selected</button>
    </form>
    <section className="panel tool-result"><h2>Comparison</h2>
      {!ready ? <ModuleState status="ready" empty="Choose at least two distinct artists available in the catalog." /> : <>
        {!sameWindow && <p className="tool-note">Analytical scores require a shared analysis date and window. Artist metadata is available below.</p>}
        <Table headers={["Metric", ...rows.map(({ name }) => name)]}>
          <tr><th scope="row">Genre</th>{rows.map((artist) => <td key={artist.id}>{displayValue(artist.genre)}</td>)}</tr>
          <tr><th scope="row">Country</th>{rows.map((artist) => <td key={artist.id}>{displayValue(artist.country)}</td>)}</tr>
          {sameWindow && metrics.map(([label, read]) => <tr key={label}><th scope="row">{label}</th>{rows.map((artist) => (
            <td key={artist.id}>{displayValue(read(artist))}</td>
          ))}</tr>)}
        </Table>
      </>}
    </section>
  </>;
}

export function Forecast({ artists, selected, data, demo }) {
  return <>
    <ToolHeader title="Forecast explorer" description="Inspect historical observations and experimental forecasts from the Intelligence API." demo={demo} />
    <ChooseArtist artists={artists} selected={selected} action="/forecast" />
    {selected && <div className="tools-stack tool-result">
      <section className="panel"><h2>Historical observations</h2>
        {data.history.rows.length ? <Table headers={["Date", "Momentum", "Daily streams"]}>{data.history.rows.map(({ date, momentum, streams }, index) => (
          <tr key={date + index}><td>{date}</td><td>{displayValue(momentum)}</td><td>{displayValue(streams)}</td></tr>
        ))}</Table> : <ModuleState status={data.history.status} />}
      </section>
      <section className="panel"><h2>Experimental forecast</h2>
        {data.forecast.metric && <p className="tool-note">Metric: {data.forecast.metric}{data.forecast.unit && ` · ${data.forecast.unit}`}</p>}
        {data.forecast.rows.length ? <Table headers={["Date", "Prediction", "Lower bound", "Upper bound"]}>{data.forecast.rows.map((row, index) => (
          <tr key={row.date + index}><td>{row.date}</td><td>{displayValue(row.value)}</td><td>{displayValue(row.lower)}</td><td>{displayValue(row.upper)}</td></tr>
        ))}</Table> : <ModuleState status={data.forecast.status} />}
      </section>
    </div>}
  </>;
}

export function Recommendations({ artists, selected, data, demo }) {
  return <>
    <ToolHeader title="Recommendations" description="Review suggested actions, priorities and supporting context for an artist." demo={demo} />
    <ChooseArtist artists={artists} selected={selected} action="/recommendations" />
    {selected && <section className="panel tool-result"><h2>Suggested actions</h2><Notes {...data} /></section>}
  </>;
}
