CREATE TABLE "pick_watch_state" (
	"account" integer PRIMARY KEY NOT NULL,
	"last_post_id" text,
	"checked_at" timestamp with time zone NOT NULL,
	"month" text NOT NULL,
	"credits" integer DEFAULT 0 NOT NULL
);
--> statement-breakpoint
ALTER TABLE "pick_watch_state" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
CREATE TABLE "posted_picks" (
	"id" integer PRIMARY KEY GENERATED ALWAYS AS IDENTITY (sequence name "posted_picks_id_seq" INCREMENT BY 1 MINVALUE 1 MAXVALUE 2147483647 START WITH 1 CACHE 1),
	"account" integer NOT NULL,
	"post_id" text NOT NULL,
	"posted_at" timestamp with time zone NOT NULL,
	"event_id" uuid NOT NULL,
	"player" text NOT NULL,
	"player_key" text NOT NULL,
	"market" text NOT NULL,
	"book" text,
	"price" double precision NOT NULL,
	"units" double precision NOT NULL,
	"fair" double precision,
	"fair_now" double precision,
	"close_fair" double precision,
	"checked_at" timestamp with time zone NOT NULL,
	"best_price" double precision,
	"best_book" text,
	"lowest_price" double precision,
	"worth_alert" boolean DEFAULT false NOT NULL,
	"notified_at" timestamp with time zone,
	"result" text,
	CONSTRAINT "posted_picks_market" CHECK ("posted_picks"."market" IN ('first', 'team_first')),
	CONSTRAINT "posted_picks_result" CHECK ("posted_picks"."result" IN ('won', 'lost', 'void')),
	CONSTRAINT "posted_picks_price" CHECK ("posted_picks"."price" > 1)
);
--> statement-breakpoint
ALTER TABLE "posted_picks" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
ALTER TABLE "posted_picks" ADD CONSTRAINT "posted_picks_event_id_events_id_fk" FOREIGN KEY ("event_id") REFERENCES "public"."events"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
CREATE UNIQUE INDEX "posted_picks_uq" ON "posted_picks" USING btree ("account","post_id","player_key","market");--> statement-breakpoint
CREATE INDEX "posted_picks_event_idx" ON "posted_picks" USING btree ("event_id");