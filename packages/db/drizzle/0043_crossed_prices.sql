CREATE TABLE "crossed_checks" (
	"event_id" uuid NOT NULL,
	"look" integer NOT NULL,
	"checked_at" timestamp with time zone NOT NULL,
	"credits_used" integer NOT NULL,
	"found" integer,
	CONSTRAINT "crossed_checks_event_id_look_pk" PRIMARY KEY("event_id","look")
);
--> statement-breakpoint
ALTER TABLE "crossed_checks" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
CREATE TABLE "crossed_prices" (
	"id" bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY (sequence name "crossed_prices_id_seq" INCREMENT BY 1 MINVALUE 1 MAXVALUE 9223372036854775807 START WITH 1 CACHE 1),
	"event_id" uuid NOT NULL,
	"bet_key" text NOT NULL,
	"book_id" text NOT NULL,
	"market" text NOT NULL,
	"who" text,
	"outcome" text NOT NULL,
	"line" numeric(6, 2),
	"american_price" integer NOT NULL,
	"opposite_price" integer NOT NULL,
	"locked" double precision NOT NULL,
	"other_book_id" text,
	"other_price" integer,
	"other_locked" double precision,
	"quotes_updated_at" timestamp with time zone NOT NULL,
	"first_seen_at" timestamp with time zone NOT NULL,
	"last_seen_at" timestamp with time zone NOT NULL,
	"checks" integer DEFAULT 1 NOT NULL,
	CONSTRAINT "crossed_prices_seen_order" CHECK ("crossed_prices"."last_seen_at" >= "crossed_prices"."first_seen_at"),
	CONSTRAINT "crossed_prices_other" CHECK (("crossed_prices"."other_book_id" IS NULL) = ("crossed_prices"."other_price" IS NULL) AND ("crossed_prices"."other_book_id" IS NULL) = ("crossed_prices"."other_locked" IS NULL))
);
--> statement-breakpoint
ALTER TABLE "crossed_prices" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
ALTER TABLE "crossed_checks" ADD CONSTRAINT "crossed_checks_event_id_events_id_fk" FOREIGN KEY ("event_id") REFERENCES "public"."events"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "crossed_prices" ADD CONSTRAINT "crossed_prices_event_id_events_id_fk" FOREIGN KEY ("event_id") REFERENCES "public"."events"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
CREATE INDEX "crossed_checks_at_idx" ON "crossed_checks" USING btree ("checked_at");--> statement-breakpoint
CREATE UNIQUE INDEX "crossed_prices_spell_uq" ON "crossed_prices" USING btree ("event_id","bet_key","first_seen_at");