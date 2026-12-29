CREATE TABLE "live_snapshots" (
	"at" timestamp with time zone PRIMARY KEY NOT NULL,
	"games" jsonb NOT NULL
);
--> statement-breakpoint
ALTER TABLE "live_snapshots" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
ALTER TABLE "price_alerts" ADD COLUMN "close_value" double precision;--> statement-breakpoint
ALTER TABLE "price_alerts" ADD COLUMN "close_pinnacle_point" numeric(5, 1);--> statement-breakpoint
ALTER TABLE "price_alerts" ADD COLUMN "close_at" timestamp with time zone;