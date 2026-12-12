"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowUpRightIcon, FloppyDiskIcon } from "@phosphor-icons/react";

const objectives = ["Build an audience", "Plan a release", "Test a new market", "Improve engagement"];

function readDraft(storageKey) {
  try { return JSON.parse(window.localStorage.getItem(storageKey) ?? "{}"); }
  catch { return {}; }
}

export default function LabDraft({ artists, kind }) {
  const [notice, setNotice] = useState("");
  const [selected, setSelected] = useState("");
  const storageKey = `vybe-${kind}-draft`;
  const isSimulator = kind === "label";

  function save(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      localStorage.setItem(storageKey, JSON.stringify({
        artist_id: form.get("artist"), objective: form.get("objective"), notes: String(form.get("notes")).trim(),
      }));
      setNotice("Draft saved in this browser.");
    } catch { setNotice("Could not save this draft in your browser."); }
  }

  function restore(event) {
    const saved = readDraft(storageKey);
    const form = event.currentTarget.form;
    if (!saved?.artist_id || !artists.some(({ id }) => id === saved.artist_id)) {
      setNotice("No saved draft found for the current catalog.");
      return;
    }
    setSelected(saved.artist_id);
    form.elements.objective.value = objectives.includes(saved.objective) ? saved.objective : objectives[0];
    form.elements.notes.value = typeof saved.notes === "string" ? saved.notes : "";
    setNotice("Draft restored.");
  }

  return <section className="panel lab-draft"><h2>{isSimulator ? "Release brief" : "Campaign brief"}</h2>
    <p>{isSimulator ? "Save a brief to use once the simulation service is connected." : "Prepare a campaign brief while the AI service is in development."}</p>
    <form onSubmit={save} className="tool-form">
      <label>Artist<select name="artist" value={selected} onChange={(event) => setSelected(event.target.value)} required>
        <option value="">Select an artist</option>{artists.map(({ id, name }) => <option value={id} key={id}>{name}</option>)}
      </select></label>
      <label>Objective<select name="objective">{objectives.map((objective) => <option key={objective}>{objective}</option>)}</select></label>
      <label className="lab-notes">Notes<textarea name="notes" rows="4" maxLength="400" /></label>
      <div className="lab-draft-actions"><button type="submit" className="primary-button"><FloppyDiskIcon size={17} /> Save draft</button>
        <button type="button" className="secondary-button" onClick={restore}>Restore draft</button></div>
    </form>
    {notice && <p className="tool-note" role="status">{notice}</p>}
    {selected && <div className="lab-draft-actions">
      <Link className="text-link" href={`/discover/${encodeURIComponent(selected)}`}>Artist profile<ArrowUpRightIcon size={15} /></Link>
      <Link className="text-link" href={`/recommendations?artist=${encodeURIComponent(selected)}`}>Recommendations<ArrowUpRightIcon size={15} /></Link>
    </div>}
  </section>;
}
