ALTER TABLE "user_bets" DROP CONSTRAINT "user_bets_shape";--> statement-breakpoint
ALTER TABLE "user_bets" ADD COLUMN "player" text;--> statement-breakpoint
ALTER TABLE "user_bets" ADD COLUMN "stat" text;--> statement-breakpoint
ALTER TABLE "user_bets" ADD COLUMN "result" text;--> statement-breakpoint
ALTER TABLE "user_bets" ADD COLUMN "close_line" numeric(5, 1);--> statement-breakpoint
ALTER TABLE "user_bets" ADD COLUMN "close_chance" double precision;--> statement-breakpoint
ALTER TABLE "user_bets" ADD COLUMN "close_seen_at" timestamp with time zone;--> statement-breakpoint
ALTER TABLE "user_bets" ADD CONSTRAINT "user_bets_prop_only" CHECK ("user_bets"."market" = 'prop' OR ("user_bets"."player" IS NULL AND "user_bets"."stat" IS NULL AND "user_bets"."result" IS NULL AND "user_bets"."close_chance" IS NULL));--> statement-breakpoint
ALTER TABLE "user_bets" ADD CONSTRAINT "user_bets_valid_result" CHECK ("user_bets"."result" IN ('win', 'loss', 'push', 'void'));--> statement-breakpoint
ALTER TABLE "user_bets" ADD CONSTRAINT "user_bets_valid_close" CHECK ("user_bets"."close_chance" > 0 AND "user_bets"."close_chance" < 1);--> statement-breakpoint
ALTER TABLE "user_bets" ADD CONSTRAINT "user_bets_shape" CHECK (CASE "user_bets"."market"
        WHEN 'spread' THEN "user_bets"."side" IN ('home', 'away') AND "user_bets"."line" IS NOT NULL
        WHEN 'total' THEN "user_bets"."side" IN ('over', 'under') AND "user_bets"."line" IS NOT NULL
        WHEN 'moneyline' THEN "user_bets"."side" IN ('home', 'away') AND "user_bets"."line" IS NULL
        WHEN 'prop' THEN "user_bets"."player" IS NOT NULL AND "user_bets"."stat" IS NOT NULL
          AND (("user_bets"."side" IN ('over', 'under') AND "user_bets"."line" IS NOT NULL) OR ("user_bets"."side" = 'yes' AND "user_bets"."line" IS NULL))
        ELSE false END);