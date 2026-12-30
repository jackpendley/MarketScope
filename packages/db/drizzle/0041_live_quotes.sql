CREATE TABLE "live_quotes" (
	"event_id" uuid PRIMARY KEY NOT NULL,
	"observed_at" timestamp with time zone NOT NULL,
	"quotes" jsonb NOT NULL
);
--> statement-breakpoint
ALTER TABLE "live_quotes" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
ALTER TABLE "live_quotes" ADD CONSTRAINT "live_quotes_event_id_events_id_fk" FOREIGN KEY ("event_id") REFERENCES "public"."events"("id") ON DELETE cascade ON UPDATE no action;