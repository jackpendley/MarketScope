CREATE TABLE "live_check_days" (
	"day" date PRIMARY KEY NOT NULL,
	"checks" integer DEFAULT 0 NOT NULL,
	"failures" integer DEFAULT 0 NOT NULL,
	"credits_used" integer DEFAULT 0 NOT NULL,
	"credits_remaining" integer,
	"error_prices" integer DEFAULT 0 NOT NULL,
	"last_check_at" timestamp with time zone
);
--> statement-breakpoint
ALTER TABLE "live_check_days" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
CREATE TABLE "price_alerts" (
	"id" bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY (sequence name "price_alerts_id_seq" INCREMENT BY 1 MINVALUE 1 MAXVALUE 9223372036854775807 START WITH 1 CACHE 1),
	"event_id" uuid NOT NULL,
	"book_id" text NOT NULL,
	"market_type" "market_type" NOT NULL,
	"selection" "selection" NOT NULL,
	"point" numeric(5, 1),
	"american_price" integer NOT NULL,
	"pinnacle_point" numeric(5, 1),
	"fair_probability" double precision NOT NULL,
	"first_value" double precision NOT NULL,
	"last_value" double precision NOT NULL,
	"book_updated_at" timestamp with time zone NOT NULL,
	"pinnacle_updated_at" timestamp with time zone NOT NULL,
	"first_seen_at" timestamp with time zone NOT NULL,
	"last_seen_at" timestamp with time zone NOT NULL,
	"checks" integer DEFAULT 1 NOT NULL,
	"ended_at" timestamp with time zone,
	"end_reason" text,
	"notified_at" timestamp with time zone,
	"app_check" text,
	"app_checked_at" timestamp with time zone,
	CONSTRAINT "price_alerts_seen_order" CHECK ("price_alerts"."last_seen_at" >= "price_alerts"."first_seen_at"),
	CONSTRAINT "price_alerts_end" CHECK (("price_alerts"."ended_at" IS NULL) = ("price_alerts"."end_reason" IS NULL)),
	CONSTRAINT "price_alerts_point" CHECK (("price_alerts"."market_type" = 'h2h') = ("price_alerts"."point" IS NULL))
);
--> statement-breakpoint
ALTER TABLE "price_alerts" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
CREATE TABLE "push_subscriptions" (
	"endpoint" text PRIMARY KEY NOT NULL,
	"user_id" text NOT NULL,
	"p256dh" text NOT NULL,
	"auth" text NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
ALTER TABLE "push_subscriptions" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
ALTER TABLE "price_alerts" ADD CONSTRAINT "price_alerts_event_id_events_id_fk" FOREIGN KEY ("event_id") REFERENCES "public"."events"("id") ON DELETE no action ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "push_subscriptions" ADD CONSTRAINT "push_subscriptions_user_id_auth_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."auth_users"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
CREATE UNIQUE INDEX "price_alerts_open_uq" ON "price_alerts" USING btree ("event_id","book_id","market_type","selection") WHERE "price_alerts"."ended_at" IS NULL;--> statement-breakpoint
CREATE INDEX "price_alerts_first_seen_idx" ON "price_alerts" USING btree ("first_seen_at" DESC NULLS FIRST);--> statement-breakpoint
CREATE INDEX "push_subscriptions_user_idx" ON "push_subscriptions" USING btree ("user_id");