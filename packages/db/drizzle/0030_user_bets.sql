CREATE TABLE "user_bets" (
	"id" bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY (sequence name "user_bets_id_seq" INCREMENT BY 1 MINVALUE 1 MAXVALUE 9223372036854775807 START WITH 1 CACHE 1),
	"user_id" text NOT NULL,
	"game_id" text NOT NULL,
	"market" text NOT NULL,
	"side" text NOT NULL,
	"line" numeric(5, 1),
	"price" integer NOT NULL,
	"book_id" text NOT NULL,
	"stake" numeric(10, 2) NOT NULL,
	"bonus_bet" boolean DEFAULT false NOT NULL,
	"strategy" text,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL,
	CONSTRAINT "user_bets_valid_price" CHECK ("user_bets"."price" <= -100 OR "user_bets"."price" >= 100),
	CONSTRAINT "user_bets_positive_stake" CHECK ("user_bets"."stake" > 0),
	CONSTRAINT "user_bets_shape" CHECK (CASE "user_bets"."market"
        WHEN 'spread' THEN "user_bets"."side" IN ('home', 'away') AND "user_bets"."line" IS NOT NULL
        WHEN 'total' THEN "user_bets"."side" IN ('over', 'under') AND "user_bets"."line" IS NOT NULL
        WHEN 'moneyline' THEN "user_bets"."side" IN ('home', 'away') AND "user_bets"."line" IS NULL
        ELSE false END)
);
--> statement-breakpoint
ALTER TABLE "user_bets" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
ALTER TABLE "user_bets" ADD CONSTRAINT "user_bets_user_id_auth_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."auth_users"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "user_bets" ADD CONSTRAINT "user_bets_game_id_nfl_games_game_id_fk" FOREIGN KEY ("game_id") REFERENCES "public"."nfl_games"("game_id") ON DELETE no action ON UPDATE no action;--> statement-breakpoint
CREATE INDEX "user_bets_user_idx" ON "user_bets" USING btree ("user_id","game_id");--> statement-breakpoint
CREATE INDEX "user_bets_game_idx" ON "user_bets" USING btree ("game_id");