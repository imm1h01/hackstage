import Arena from "@/components/arena";
import demoArtists from "../../../../services/label-simulator/data/artists.json";

export const metadata = { title: "A&R Arena · VYBE" };

export default function ArenaPage() {
  const artists = demoArtists.map(({ id, name, genre, country, breakout_score, metrics }) =>
    ({ id, name, genre, country, breakout_score, metrics }));
  return <Arena artists={artists} />;
}
