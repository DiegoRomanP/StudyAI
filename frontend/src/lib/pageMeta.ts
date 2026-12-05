import { useEffect } from "react";

export const SITE_URL = "https://studyinflow.app";

export type PageMeta = { title: string; description?: string; path?: string; noindex?: boolean };
type HeadTag = ["meta" | "link", "name" | "property" | "rel", string, "content" | "href"];

const DESCRIPTION: HeadTag = ["meta", "name", "description", "content"];
const ROBOTS: HeadTag = ["meta", "name", "robots", "content"];
const CANONICAL: HeadTag = ["link", "rel", "canonical", "href"];
const OG_TITLE: HeadTag = ["meta", "property", "og:title", "content"];
const OG_DESCRIPTION: HeadTag = ["meta", "property", "og:description", "content"];
const OG_URL: HeadTag = ["meta", "property", "og:url", "content"];

function setHeadTag([tag, key, id, attr]: HeadTag, value: string | null) {
  let element = document.head.querySelector(`${tag}[${key}="${id}"]`);
  if (value === null) {
    element?.remove();
    return;
  }
  if (!element) {
    element = document.createElement(tag);
    element.setAttribute(key, id);
    document.head.append(element);
  }
  element.setAttribute(attr, value);
}

export const serverPageMeta: { current?: PageMeta } = {};

export function usePageMeta({ title, description, path, noindex = false }: PageMeta) {
  if (import.meta.env.SSR) serverPageMeta.current = { title, description, path, noindex };
  useEffect(() => {
    document.title = title;
    setHeadTag(OG_TITLE, title);
    if (description) {
      setHeadTag(DESCRIPTION, description);
      setHeadTag(OG_DESCRIPTION, description);
    }
    const url = path === undefined ? null : SITE_URL + path;
    setHeadTag(CANONICAL, url);
    setHeadTag(OG_URL, url);
    setHeadTag(ROBOTS, noindex ? "noindex, nofollow" : null);
  }, [title, description, path, noindex]);
}
