ALTER TABLE "nfl_player_values" DROP CONSTRAINT "nfl_player_values_kind";--> statement-breakpoint
ALTER TABLE "nfl_player_values" ADD COLUMN "quality_per_play" double precision;--> statement-breakpoint
ALTER TABLE "nfl_player_values" ADD COLUMN "expected_plays" double precision;--> statement-breakpoint
ALTER TABLE "nfl_player_values" ADD COLUMN "components" jsonb;--> statement-breakpoint
ALTER TABLE "nfl_player_values" ADD COLUMN "model" text DEFAULT 'MS-067b' NOT NULL;--> statement-breakpoint
ALTER TABLE "nfl_player_values" ADD CONSTRAINT "nfl_player_values_kind" CHECK ("nfl_player_values"."kind" IN ('season', 'forecast', 'current'));