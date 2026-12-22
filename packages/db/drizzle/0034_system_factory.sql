CREATE TABLE "factory_runs" (
	"id" bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY (sequence name "factory_runs_id_seq" INCREMENT BY 1 MINVALUE 1 MAXVALUE 9223372036854775807 START WITH 1 CACHE 1),
	"slate" text NOT NULL,
	"ran_at" timestamp with time zone DEFAULT now() NOT NULL,
	"git_commit" text NOT NULL,
	"through" timestamp with time zone NOT NULL,
	"info" jsonb NOT NULL,
	CONSTRAINT "factory_runs_slate" CHECK ("factory_runs"."slate" IN ('prices', 'openers', 'closing'))
);
--> statement-breakpoint
ALTER TABLE "factory_runs" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
CREATE TABLE "factory_systems" (
	"id" text PRIMARY KEY NOT NULL,
	"run_id" bigint NOT NULL,
	"family" text NOT NULL,
	"market" text NOT NULL,
	"source" text NOT NULL,
	"hours" integer,
	"conditions" text[] NOT NULL,
	"games_early" integer NOT NULL,
	"early" double precision NOT NULL,
	"games_later" integer NOT NULL,
	"later" double precision NOT NULL,
	"bets" integer NOT NULL,
	"mean" double precision NOT NULL,
	"se" double precision NOT NULL,
	"estimate" double precision NOT NULL,
	"stage" text NOT NULL,
	CONSTRAINT "factory_systems_stage" CHECK ("factory_systems"."stage" IN ('scored', 'passed', 'validated')),
	CONSTRAINT "factory_systems_family" CHECK ("factory_systems"."family" IN ('model', 'movement', 'price', 'situation')),
	CONSTRAINT "factory_systems_market" CHECK ("factory_systems"."market" IN ('spreads', 'totals'))
);
--> statement-breakpoint
ALTER TABLE "factory_systems" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
ALTER TABLE "factory_systems" ADD CONSTRAINT "factory_systems_run_id_factory_runs_id_fk" FOREIGN KEY ("run_id") REFERENCES "public"."factory_runs"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
CREATE INDEX "factory_runs_slate_idx" ON "factory_runs" USING btree ("slate","ran_at" DESC NULLS LAST);--> statement-breakpoint
CREATE INDEX "factory_systems_run_idx" ON "factory_systems" USING btree ("run_id","estimate" DESC NULLS LAST);