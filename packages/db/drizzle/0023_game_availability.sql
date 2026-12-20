CREATE TABLE "nfl_game_availability" (
	"model_version" text NOT NULL,
	"game_id" text NOT NULL,
	"team" text NOT NULL,
	"player_id" text NOT NULL,
	"player_name" text NOT NULL,
	"position" text,
	"unit" text NOT NULL,
	"report_status" text,
	"practice_status" text,
	"roster_status" text,
	"roster_code" text,
	"reserve_label" text,
	"reserve_since_week" integer,
	"games_missed" integer,
	"games_until_eligible" integer,
	"past_regular_season" boolean,
	"recent_share" double precision,
	"starter_share" double precision,
	"p_miss" double precision NOT NULL,
	"impact" double precision NOT NULL,
	"in_model" boolean NOT NULL,
	"source" text,
	"qb_role" text,
	"qb_rating" double precision,
	"significant" boolean NOT NULL,
	"predicted_at" timestamp with time zone NOT NULL,
	CONSTRAINT "nfl_game_availability_model_version_game_id_team_player_id_pk" PRIMARY KEY("model_version","game_id","team","player_id"),
	CONSTRAINT "nfl_game_availability_p_range" CHECK ("nfl_game_availability"."p_miss" >= 0 AND "nfl_game_availability"."p_miss" <= 1)
);
--> statement-breakpoint
ALTER TABLE "nfl_game_availability" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
ALTER TABLE "nfl_game_availability" ADD CONSTRAINT "nfl_game_availability_game_id_nfl_games_game_id_fk" FOREIGN KEY ("game_id") REFERENCES "public"."nfl_games"("game_id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "nfl_game_availability" ADD CONSTRAINT "nfl_game_availability_team_nfl_teams_abbr_fk" FOREIGN KEY ("team") REFERENCES "public"."nfl_teams"("abbr") ON DELETE no action ON UPDATE no action;--> statement-breakpoint
CREATE INDEX "nfl_game_availability_game_idx" ON "nfl_game_availability" USING btree ("game_id");