"use client";

import { createContext, useContext, useEffect, useState } from "react";

const ArtistSelection = createContext(null);

export function ArtistSelectionProvider({ children }) {
  const [artist, setArtist] = useState(null);
  return <ArtistSelection.Provider value={{ artist, setArtist }}>{children}</ArtistSelection.Provider>;
}

export function useArtistSelection() {
  return useContext(ArtistSelection);
}

export function SelectedArtist({ context }) {
  const selection = useArtistSelection();
  const setArtist = selection?.setArtist;
  useEffect(() => { setArtist?.(context); }, [context, setArtist]);
  return null;
}

export function DiscoveryMode({ real }) {
  const setArtist = useArtistSelection()?.setArtist;
  useEffect(() => {
    setArtist?.((artist) => artist && (artist.dataMode !== "synthetic") === real ? artist : null);
  }, [real, setArtist]);
  return null;
}
