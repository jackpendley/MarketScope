"use client";

import { useRouter } from "next/navigation";
import { useTransition, type ComponentProps, type FormEvent } from "react";
import { AppLink } from "@/components/app-link";

/**
 * A filter form whose choices live in the URL. The browser would reload the whole page and start at its
 * top; this asks for the same address through the router, so only the results change and the reader
 * stays put (ADR-163). Without JavaScript it is still a plain GET form.
 *
 * The page isn't rebuilt, so give each field a `key` with its current value: when a link or the back
 * button changes the filters, the field follows.
 */
export function FilterForm({
  action,
  className = "",
  ...props
}: Omit<ComponentProps<"form">, "action" | "method" | "onSubmit"> & { action: string }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const params = new URLSearchParams();
    for (const [name, value] of new FormData(e.currentTarget))
      if (typeof value === "string") params.append(name, value);
    startTransition(() => router.push(`${action}?${params}`, { scroll: false }));
  };
  return (
    <form
      {...props}
      action={action}
      onSubmit={submit}
      aria-busy={pending}
      className={`${className} transition-opacity aria-busy:opacity-60`}
    />
  );
}

/** The link that clears a filter form, along with anything typed but not applied yet. */
export function FilterReset(props: ComponentProps<typeof AppLink>) {
  return <AppLink {...props} onClick={(e) => e.currentTarget.closest("form")?.reset()} />;
}
