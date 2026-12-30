CREATE TABLE "user_bankrolls" (
	"user_id" text PRIMARY KEY NOT NULL,
	"dollars" integer NOT NULL,
	"updated_at" timestamp with time zone DEFAULT now() NOT NULL,
	CONSTRAINT "user_bankrolls_dollars" CHECK ("user_bankrolls"."dollars" BETWEEN 1 AND 10000000)
);
--> statement-breakpoint
ALTER TABLE "user_bankrolls" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
ALTER TABLE "user_bankrolls" ADD CONSTRAINT "user_bankrolls_user_id_auth_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."auth_users"("id") ON DELETE cascade ON UPDATE no action;