"use client";
import { useEffect, useState } from "react";
import { getJSON, inOrg } from "./api";
import { orgById, type Org } from "./orgs";

/** An organisation as this visitor set it up in the console. Until the answer arrives, or if it fails, the start values are used. */
export function useOrg(id: string): Org {
  const [saved, setSaved] = useState<Org | null>(null);
  useEffect(() => {
    let left = false;
    getJSON<Org>("v1/org", inOrg("U1001", id)).then((org) => { if (!left) setSaved(org); })
      .catch(() => undefined); // the start values stay on screen; the chat reports a real failure
    return () => { left = true; };
  }, [id]);
  return saved?.id === id ? saved : orgById(id);
}
