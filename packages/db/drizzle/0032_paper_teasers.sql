CREATE TABLE "paper_teasers" (
	"id" bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY (sequence name "paper_teasers_id_seq" INCREMENT BY 1 MINVALUE 1 MAXVALUE 9223372036854775807 START WITH 1 CACHE 1),
	"strategy" text NOT NULL,
	"mode" text NOT NULL,
	"season" integer NOT NULL,
	"week" integer NOT NULL,
	"bookmaker_key" text NOT NULL,
	"quote_observed_at" timestamp with time zone NOT NULL,
	"placed_at" timestamp with time zone DEFAULT now() NOT NULL,
	"game1" text NOT NULL,
	"kickoff1" timestamp with time zone NOT NULL,
	"side1" text NOT NULL,
	"line1" numeric(5, 1) NOT NULL,
	"teased1" numeric(5, 1) NOT NULL,
	"result1" text,
	"game2" text NOT NULL,
	"kickoff2" timestamp with time zone NOT NULL,
	"side2" text NOT NULL,
	"line2" numeric(5, 1) NOT NULL,
	"teased2" numeric(5, 1) NOT NULL,
	"result2" text,
	"graded_at" timestamp with time zone,
	CONSTRAINT "paper_teasers_leg1_uq" UNIQUE("strategy","mode","game1"),
	CONSTRAINT "paper_teasers_leg2_uq" UNIQUE("strategy","mode","game2"),
	CONSTRAINT "paper_teasers_mode" CHECK ("paper_teasers"."mode" IN ('live', 'reconstructed', 'synthetic')),
	CONSTRAINT "paper_teasers_two_games" CHECK ("paper_teasers"."game1" <> "paper_teasers"."game2"),
	CONSTRAINT "paper_teasers_order" CHECK ("paper_teasers"."kickoff1" <= "paper_teasers"."kickoff2" AND "paper_teasers"."quote_observed_at" < "paper_teasers"."kickoff1"),
	CONSTRAINT "paper_teasers_live_before_kickoff" CHECK ("paper_teasers"."mode" <> 'live' OR "paper_teasers"."placed_at" < "paper_teasers"."kickoff1"),
	CONSTRAINT "paper_teasers_results" CHECK (("paper_teasers"."result1" IS NULL OR "paper_teasers"."result1" IN ('win', 'loss', 'push'))
        AND ("paper_teasers"."result2" IS NULL OR "paper_teasers"."result2" IN ('win', 'loss', 'push')))
);
--> statement-breakpoint
ALTER TABLE "paper_teasers" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
CREATE TABLE "system_picks" (
	"strategy" text NOT NULL,
	"game_id" text NOT NULL,
	"market" text NOT NULL,
	"side" text NOT NULL,
	"line" numeric(5, 1) NOT NULL,
	"teased_line" numeric(5, 1),
	"bookmaker_key" text NOT NULL,
	"quote_observed_at" timestamp with time zone NOT NULL,
	"estimate" double precision,
	"computed_at" timestamp with time zone DEFAULT now() NOT NULL,
	CONSTRAINT "system_picks_strategy_game_id_pk" PRIMARY KEY("strategy","game_id"),
	CONSTRAINT "system_picks_market" CHECK ("system_picks"."market" IN ('spread', 'total', 'teaser_leg'))
);
--> statement-breakpoint
ALTER TABLE "system_picks" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
ALTER TABLE "paper_teasers" ADD CONSTRAINT "paper_teasers_bookmaker_key_bookmakers_key_fk" FOREIGN KEY ("bookmaker_key") REFERENCES "public"."bookmakers"("key") ON DELETE no action ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "paper_teasers" ADD CONSTRAINT "paper_teasers_game1_nfl_games_game_id_fk" FOREIGN KEY ("game1") REFERENCES "public"."nfl_games"("game_id") ON DELETE no action ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "paper_teasers" ADD CONSTRAINT "paper_teasers_game2_nfl_games_game_id_fk" FOREIGN KEY ("game2") REFERENCES "public"."nfl_games"("game_id") ON DELETE no action ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "system_picks" ADD CONSTRAINT "system_picks_game_id_nfl_games_game_id_fk" FOREIGN KEY ("game_id") REFERENCES "public"."nfl_games"("game_id") ON DELETE no action ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "system_picks" ADD CONSTRAINT "system_picks_bookmaker_key_bookmakers_key_fk" FOREIGN KEY ("bookmaker_key") REFERENCES "public"."bookmakers"("key") ON DELETE no action ON UPDATE no action;--> statement-breakpoint
CREATE INDEX "paper_teasers_season_idx" ON "paper_teasers" USING btree ("season","strategy");--> statement-breakpoint
-- Tickets are immutable once placed, like paper_positions (ADR-056): only the grading columns may change,
-- and a live ticket can never be deleted.
CREATE OR REPLACE FUNCTION paper_teasers_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = '' AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF OLD.mode = 'live' THEN
      RAISE EXCEPTION 'live paper teasers cannot be deleted (id %)', OLD.id;
    END IF;
    RETURN OLD;
  END IF;
  IF (to_jsonb(NEW) - 'result1' - 'result2' - 'graded_at')
     IS DISTINCT FROM (to_jsonb(OLD) - 'result1' - 'result2' - 'graded_at') THEN
    RAISE EXCEPTION 'paper teaser placement is immutable (id %); only grading columns may change', OLD.id;
  END IF;
  RETURN NEW;
END;
$$;
--> statement-breakpoint
CREATE TRIGGER paper_teasers_guard
  BEFORE UPDATE OR DELETE ON paper_teasers
  FOR EACH ROW EXECUTE FUNCTION paper_teasers_guard();
