CREATE TABLE "nfl_news_polls" (
	"source" text NOT NULL,
	"polled_at" timestamp with time zone NOT NULL,
	"entries" integer NOT NULL,
	CONSTRAINT "nfl_news_polls_source_polled_at_pk" PRIMARY KEY("source","polled_at")
);
--> statement-breakpoint
ALTER TABLE "nfl_news_polls" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
CREATE TABLE "nfl_news_status" (
	"id" bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY (sequence name "nfl_news_status_id_seq" INCREMENT BY 1 MINVALUE 1 MAXVALUE 9223372036854775807 START WITH 1 CACHE 1),
	"source" text NOT NULL,
	"player_key" text NOT NULL,
	"content_hash" text NOT NULL,
	"gsis_id" text,
	"player_name" text NOT NULL,
	"team" text NOT NULL,
	"position" text,
	"status" text,
	"depth_order" integer,
	"injury" text,
	"return_date" date,
	"note" text,
	"source_updated_at" timestamp with time zone,
	"first_seen_at" timestamp with time zone NOT NULL,
	"last_seen_at" timestamp with time zone NOT NULL,
	CONSTRAINT "nfl_news_status_state_key" UNIQUE("source","player_key","content_hash"),
	CONSTRAINT "nfl_news_status_source" CHECK ("nfl_news_status"."source" IN ('espn', 'sleeper'))
);
--> statement-breakpoint
ALTER TABLE "nfl_news_status" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
ALTER TABLE "nfl_game_availability" ADD COLUMN "value_when_playing" double precision;--> statement-breakpoint
ALTER TABLE "nfl_game_availability" ADD COLUMN "return_rate" double precision;--> statement-breakpoint
ALTER TABLE "nfl_game_availability" ADD COLUMN "return_rate_n" integer;--> statement-breakpoint
CREATE INDEX "nfl_news_status_player_idx" ON "nfl_news_status" USING btree ("gsis_id","source","last_seen_at");--> statement-breakpoint
CREATE INDEX "nfl_news_status_seen_idx" ON "nfl_news_status" USING btree ("source","last_seen_at");