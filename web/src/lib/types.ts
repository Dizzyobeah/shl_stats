// The shapes api.py returns (views.py builds them). A table cell is a value, a link, or several links (a player's clubs).
export type Link = { text: string; href?: string; logo?: string | null; colour?: string; zone?: Zone }; // logo/colour: the club mark before its name; zone: a standings place
export type Zone = "final" | "qualify" | "playout";
export type Cell = string | number | boolean | null | Link | Link[];
export type Table = { columns: string[]; rows: Cell[][] };

export type Stage = { key: string; label: string };
export type League = { key: string; label: string; series_menu: boolean;
  parent: string | null; titles: string[]; stages: Stage[] };

export type Race = {
  title: string;
  ready: boolean;
  seasons: string[];
  teams: Record<string, { name: string; counts: number[]; colour: string; logo: string | null }>;
};

export type TitleRow = { team_id: string; name: string; titles: number; seasons: string[]; colour: string; logo: string | null };
export type Titles = { ready: boolean; kinds: string[]; kind: string; caption: string; rows: TitleRow[] };

export type Leaders = { ready: boolean; title: string; caption: string; season: string | null; table: Table };

export type Player = {
  name: string;
  bio: string;
  photo: string | null;
  goalie: boolean;
  careers: { stage: string; label: string; table: Table }[];
  seasons: Table;
  log: { season: string; table: Table }[];
};

export type Roster = { season: string; skaters: Table | null; goalies: Table | null };
export type Team = {
  name: string;
  titles: string[];
  club: { facts: [string, string][]; links: Link[] } | null;
  stats: Table;
  active_season: string | null;
  rosters: Roster[];
};

export type SeriesSeason = { season: string; series: { name: string; url: string; kind: string; read: string | null }[] };
export type SeasonStage = { stage: string; label: string; players: Table | null; goalies: Table | null };
export type Season = { name: string; champion_line: string; standings: Table; series: SeriesSeason[] | null; stages: SeasonStage[] | null };
export type CupTie = { tie: string; home: string; away: string; score: string };
export type Section = { title: string; table?: Table; rounds?: { name: string; ties: CupTie[] }[] };
export type Standings = { ready: boolean; season: string | null; source: string; sections: Section[] };
export type Today = { date: string; kind: "today" | "upcoming" | "latest" | "over"; winner: string | null; decided: "playoffs" | "table"; live: boolean; table: Table | null };
export type Series = { title: string; tree: SeriesSeason[] };

export type Games = {
  ready: boolean;
  seasons: string[];
  season: string | null;
  teams: { id: string; name: string }[];
  team: string | null;
  table: Table | null;
};

export type Hit = { label: string; url: string };
export type Search = { players: Hit[]; teams: Hit[]; seasons: Hit[] };
