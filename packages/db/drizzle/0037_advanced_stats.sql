CREATE TABLE "nfl_advanced_stats" (
	"gsis_id" text NOT NULL,
	"season" integer NOT NULL,
	"role" text NOT NULL,
	"player_name" text NOT NULL,
	"position" text NOT NULL,
	"team" text,
	"games" integer NOT NULL,
	"volume" integer NOT NULL,
	"metrics" jsonb NOT NULL,
	"as_of" timestamp with time zone NOT NULL,
	CONSTRAINT "nfl_advanced_stats_gsis_id_season_role_pk" PRIMARY KEY("gsis_id","season","role"),
	CONSTRAINT "nfl_advanced_stats_role" CHECK ("nfl_advanced_stats"."role" IN ('passing', 'rushing', 'receiving'))
);
--> statement-breakpoint
ALTER TABLE "nfl_advanced_stats" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
CREATE INDEX "nfl_advanced_stats_team_idx" ON "nfl_advanced_stats" USING btree ("team","season");