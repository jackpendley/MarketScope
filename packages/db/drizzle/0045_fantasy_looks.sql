CREATE TABLE "fantasy_looks" (
	"event_id" uuid NOT NULL,
	"look" integer NOT NULL,
	"checked_at" timestamp with time zone NOT NULL,
	"credits_used" integer NOT NULL,
	"sides" integer,
	"picks" jsonb,
	CONSTRAINT "fantasy_looks_event_id_look_pk" PRIMARY KEY("event_id","look")
);
--> statement-breakpoint
ALTER TABLE "fantasy_looks" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
ALTER TABLE "fantasy_looks" ADD CONSTRAINT "fantasy_looks_event_id_events_id_fk" FOREIGN KEY ("event_id") REFERENCES "public"."events"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
CREATE INDEX "fantasy_looks_at_idx" ON "fantasy_looks" USING btree ("checked_at");