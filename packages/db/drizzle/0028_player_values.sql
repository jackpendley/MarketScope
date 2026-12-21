CREATE TABLE "nfl_player_values" (
	"gsis_id" text NOT NULL,
	"season" integer NOT NULL,
	"kind" text NOT NULL,
	"player_name" text NOT NULL,
	"position_group" text NOT NULL,
	"team" text,
	"plays" integer NOT NULL,
	"games" integer NOT NULL,
	"points_per_game" double precision NOT NULL,
	"war" double precision,
	"rank_in_group" integer,
	"as_of" timestamp with time zone NOT NULL,
	CONSTRAINT "nfl_player_values_gsis_id_season_kind_pk" PRIMARY KEY("gsis_id","season","kind"),
	CONSTRAINT "nfl_player_values_kind" CHECK ("nfl_player_values"."kind" IN ('season', 'forecast')),
	CONSTRAINT "nfl_player_values_group" CHECK ("nfl_player_values"."position_group" IN ('QB', 'RB', 'WR', 'TE', 'OL', 'DL', 'LB', 'DB'))
);
--> statement-breakpoint
ALTER TABLE "nfl_player_values" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
CREATE INDEX "nfl_player_values_board_idx" ON "nfl_player_values" USING btree ("season","kind","position_group","rank_in_group");--> statement-breakpoint
CREATE INDEX "nfl_player_values_team_idx" ON "nfl_player_values" USING btree ("team","season","kind");