ALTER TABLE "auth_users" ADD COLUMN "time_zone" text;--> statement-breakpoint
ALTER TABLE "user_bets" ADD COLUMN "max_stake" numeric(10, 2);--> statement-breakpoint
ALTER TABLE "auth_users" ADD CONSTRAINT "auth_users_time_zone_length" CHECK (char_length("auth_users"."time_zone") <= 64);--> statement-breakpoint
ALTER TABLE "user_bets" ADD CONSTRAINT "user_bets_positive_max_stake" CHECK ("user_bets"."max_stake" > 0);