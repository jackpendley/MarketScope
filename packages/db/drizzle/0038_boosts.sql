CREATE TABLE "boost_price_checks" (
	"id" bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY (sequence name "boost_price_checks_id_seq" INCREMENT BY 1 MINVALUE 1 MAXVALUE 9223372036854775807 START WITH 1 CACHE 1),
	"user_id" text NOT NULL,
	"kind" text NOT NULL,
	"started_at" timestamp with time zone DEFAULT now() NOT NULL,
	"finished_at" timestamp with time zone,
	"credits_used" integer NOT NULL,
	"credits_remaining" integer,
	"outcome" text,
	"prices" jsonb,
	CONSTRAINT "boost_price_checks_kind" CHECK ("boost_price_checks"."kind" IN ('prices', 'screenshot')),
	CONSTRAINT "boost_price_checks_credits" CHECK ("boost_price_checks"."credits_used" >= 0)
);
--> statement-breakpoint
ALTER TABLE "boost_price_checks" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
CREATE TABLE "user_boosts" (
	"id" bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY (sequence name "user_boosts_id_seq" INCREMENT BY 1 MINVALUE 1 MAXVALUE 9223372036854775807 START WITH 1 CACHE 1),
	"user_id" text NOT NULL,
	"match_key" text NOT NULL,
	"as_read" jsonb NOT NULL,
	"terms" jsonb NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL,
	"updated_at" timestamp with time zone DEFAULT now() NOT NULL,
	CONSTRAINT "user_boosts_match_uq" UNIQUE("user_id","match_key"),
	CONSTRAINT "user_boosts_objects" CHECK (jsonb_typeof("user_boosts"."as_read") = 'object' AND jsonb_typeof("user_boosts"."terms") = 'object')
);
--> statement-breakpoint
ALTER TABLE "user_boosts" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
ALTER TABLE "boost_price_checks" ADD CONSTRAINT "boost_price_checks_user_id_auth_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."auth_users"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "user_boosts" ADD CONSTRAINT "user_boosts_user_id_auth_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."auth_users"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
CREATE INDEX "boost_price_checks_user_idx" ON "boost_price_checks" USING btree ("user_id","started_at" DESC NULLS FIRST);