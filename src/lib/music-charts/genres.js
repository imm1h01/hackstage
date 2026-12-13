// VYBE genre categories. Every genre label in VYBE goes through the same rules: Apple Music and Deezer chart genres,
// and the MusicBrainz, ListenBrainz and Wikidata genres of catalog artists. Trends, chart fit and catalog filters
// therefore compare the same categories everywhere. Documented in vybe-intelligence/DATA_COLLECTION.md.

export const TAXONOMY_VERSION = "vybe-genres-1";

// [id, label, keyword phrases]. A label takes the category of its longest matching phrase.
// Equally long matches go to the category listed first, so "latin pop" is Latin and "indie rock" is Alternative.
const definitions = [
  ["children", "Children's music", ["children", "childrens", "kids", "nursery", "lullaby", "lullabies"]],
  ["christian", "Christian & gospel", ["christian", "gospel", "worship", "ccm", "praise", "hymn", "hymns"]],
  ["soundtrack", "Soundtrack", ["soundtrack", "soundtracks", "ost", "film score", "film music", "game music", "video game music",
    "films games", "musical theatre", "musical theater", "show tunes", "broadway", "cinematic"]],
  ["asian-pop", "K-pop, J-pop & Asian pop", ["k pop", "kpop", "j pop", "jpop", "j rock", "jrock", "c pop", "cpop", "mandopop",
    "cantopop", "t pop", "tpop", "thai pop", "p pop", "v pop", "opm", "pinoy", "pilipino", "manila sound", "kundiman", "luk thung", "mor lam", "dangdut", "enka",
    "kayokyoku", "city pop", "visual kei", "anime", "vocaloid", "asian"]],
  ["indian", "Indian", ["indian", "bollywood", "filmi", "bhangra", "punjabi", "carnatic", "hindustani", "desi", "tollywood",
    "kollywood", "qawwali", "ghazal"]],
  ["latin", "Latin", ["latin", "latino", "latina", "reggaeton", "salsa", "bachata", "merengue", "cumbia", "tango", "bolero",
    "ranchera", "corrido", "corridos", "banda", "norteno", "sierreno", "tejano", "mariachi", "musica mexicana", "regional mexican",
    "regional mexicano", "zamba", "chacarera", "chamame", "joropo", "candombe", "urbano", "dembow", "vallenato", "son cubano", "mambo", "cha cha", "timba", "guaracha", "trova", "nueva cancion", "tropical"]],
  ["brazilian", "Brazilian", ["brazilian", "mpb", "sertanejo", "samba", "bossa nova", "funk carioca", "baile funk", "brazilian funk",
    "funk brasileiro", "forro", "axe", "pagode", "arrocha", "piseiro", "brega", "tecnobrega"]],
  ["african", "African", ["african", "afrobeat", "afrobeats", "afropop", "afro pop", "afroswing", "afro fusion", "afrofusion",
    "amapiano", "highlife", "bongo flava", "gqom", "kwaito", "coupe decale", "ndombolo", "soukous", "makossa", "mbalax", "kizomba"]],
  ["world", "World & regional", ["world", "worldbeat", "manele", "turbo folk", "chalga", "balkan", "laiko", "rebetiko", "arabic",
    "rai", "khaleeji", "dabke", "flamenco", "fado", "klezmer", "turkish", "arabesk", "mizrahi", "zouk", "kompa", "gypsy",
    "romani", "lautareasca", "lautari", "etno"]],
  ["reggae", "Reggae & dancehall", ["reggae", "dancehall", "dub", "ska", "rocksteady", "ragga", "soca", "calypso", "lovers rock"]],
  ["metal", "Metal", ["metal", "metalcore", "deathcore", "grindcore", "djent", "sludge", "doom", "thrash", "nwobhm"]],
  ["hip-hop", "Hip-hop & rap", ["hip hop", "hiphop", "rap", "rapping", "trap", "drill", "grime", "boom bap", "gangsta",
    "horrorcore", "crunk", "phonk", "turntablism"]],
  ["jazz", "Jazz", ["jazz", "bebop", "hard bop", "post bop", "swing", "big band", "dixieland", "ragtime", "gypsy jazz"]],
  ["blues", "Blues", ["blues", "boogie woogie"]],
  ["rnb-soul", "R&B & soul", ["r and b", "rnb", "rhythm and blues", "soul", "funk", "neo soul", "motown", "quiet storm",
    "new jack swing", "doo wop"]],
  ["country", "Country", ["country", "americana", "bluegrass", "honky tonk", "red dirt", "western swing"]],
  ["folk", "Folk & singer-songwriter", ["folk", "folklore", "neofolk", "singer songwriter", "celtic", "polka", "shanty", "muzica populara"]],
  ["alternative", "Alternative & indie", ["alternative", "indie", "shoegaze", "dream pop", "post punk", "emo", "new wave",
    "britpop", "grunge", "screamo", "post hardcore", "noise pop", "jangle pop", "bedroom pop", "post rock", "slowcore", "math rock", "lo fi", "lofi"]],
  ["rock", "Rock", ["rock", "punk", "pop rock", "prog", "rockabilly", "glam", "krautrock"]],
  ["electronic", "Electronic & dance", ["electronic", "electronica", "electro", "edm", "house", "techno", "trance", "psytrance",
    "dubstep", "drum and bass", "drum n bass", "drumnbass", "dnb", "jungle", "uk garage", "garage", "breakbeat", "hardstyle",
    "gabber", "frenchcore", "happy hardcore", "bassline", "berlin school", "ambient", "downtempo", "chillout", "idm", "synthwave", "vaporwave", "chiptune", "glitch",
    "dance", "disco", "eurodance", "big room", "moombahton", "future bass", "industrial", "trip hop", "electro swing",
    "dub techno", "tropical house", "footwork", "breakcore"]],
  ["pop", "Pop", ["pop", "electropop", "synthpop", "synth pop", "dance pop", "europop", "schlager", "chanson", "variete",
    "ballad", "estrada", "ye ye", "hyperpop", "adult contemporary", "boy band", "girl group", "bubblegum"]],
  ["classical", "Classical", ["classical", "opera", "operetta", "symphony", "symphonic", "orchestral", "baroque", "chamber",
    "choral", "neoclassical", "early music"]],
  // Last, so "experimental rock" stays Rock and "noise pop" stays Alternative.
  ["experimental", "Experimental & avant-garde", ["experimental", "avant garde", "noise", "drone", "musique concrete", "sound art",
    "sound collage", "free improvisation", "electroacoustic"]],
];

// Labels that describe a season, an occasion or a format rather than a musical genre.
const ignored = new Set(["music", "holiday", "christmas", "christmas music", "seasonal", "instrumental",
  "spoken word", "comedy", "vocal", "easy listening", "new age", "fitness", "karaoke", "podcast", "podcasts", "audiobooks"]);

export const CATEGORIES = Object.freeze(definitions.map(([id, label], order) => Object.freeze({ id, label, order })));
export const categoryIds = CATEGORIES.map(({ id }) => id);
const byId = new Map(CATEGORIES.map((category) => [category.id, category]));

export function tokens(label) {
  if (typeof label !== "string") return [];
  return label.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().replace(/&/g, " and ").replace(/['’`]/g, "")
    .replace(/[^a-z0-9]+/g, " ").trim().split(" ").filter(Boolean);
}

const phrases = definitions.flatMap(([id, , keywords], order) => keywords.map((phrase) => ({ id, order, words: tokens(phrase) })))
  .sort((first, second) => second.words.length - first.words.length || first.order - second.order);

function contains(words, phrase) {
  for (let start = 0; start + phrase.length <= words.length; start += 1) {
    if (phrase.every((word, index) => words[start + index] === word)) return true;
  }
  return false;
}

const memo = new Map();

/** VYBE category ID for one genre label from any source, or null when the label names no genre VYBE tracks. */
export function labelCategory(label) {
  const words = tokens(label);
  if (!words.length) return null;
  const key = words.join(" ");
  if (memo.has(key)) return memo.get(key);
  // Phrases are sorted longest first, then in category order, so the first match is the right one.
  const match = ignored.has(key) ? null : phrases.find(({ words: phrase }) => contains(words, phrase))?.id ?? null;
  if (memo.size < 5000) memo.set(key, match);
  return match;
}

/** Category of the first label that maps to one. Sources list a track's primary genre first. */
export function labelsCategory(labels) {
  for (const label of Array.isArray(labels) ? labels : []) {
    const category = labelCategory(label);
    if (category) return category;
  }
  return null;
}

/** Every category an artist's genre labels map to, in the order the labels list them. */
export function categoriesOf(labels) {
  return [...new Set((Array.isArray(labels) ? labels : []).map(labelCategory).filter(Boolean))];
}

export function categoryLabel(id) {
  return byId.get(id)?.label ?? null;
}

export function isCategory(value) {
  return typeof value === "string" && byId.has(value);
}

/** The raw labels among `labels` that map to the category, for filtering data stored with source labels. */
export function labelsInCategory(labels, id) {
  return (Array.isArray(labels) ? labels : []).filter((label) => labelCategory(label) === id);
}

/** Categories present in a list of labels, in taxonomy order, for filter menus. */
export function categoryOptions(labels) {
  const present = new Set(categoriesOf(labels));
  return CATEGORIES.filter(({ id }) => present.has(id)).map(({ id, label }) => ({ id, label }));
}

/**
 * Artist categories from chart entries that carry source genre labels (Apple Music song genres, Deezer album genres).
 * The most frequent category wins; ties go to the earlier category. Entries without labels, such as YouTube videos,
 * borrow their artist's category from this index.
 */
export function artistCategoryIndex(entryLists) {
  const counts = new Map();
  for (const entries of entryLists) {
    for (const entry of entries ?? []) {
      const category = labelsCategory(entry?.genres);
      if (!category || !entry.artistKey) continue;
      const artist = counts.get(entry.artistKey) ?? new Map();
      artist.set(category, (artist.get(category) ?? 0) + 1);
      counts.set(entry.artistKey, artist);
    }
  }
  return new Map([...counts].map(([artistKey, artist]) => [artistKey, [...artist].sort((first, second) =>
    second[1] - first[1] || byId.get(first[0]).order - byId.get(second[0]).order)[0][0]]));
}

/** Category of one chart entry: from its own genre labels, else from its artist's other chart entries. */
export function entryCategory(labels, artistKey, index) {
  const own = labelsCategory(labels);
  if (own) return { category: own, basis: "label" };
  const borrowed = index?.get(artistKey) ?? null;
  return { category: borrowed, basis: borrowed ? "artist" : null };
}
