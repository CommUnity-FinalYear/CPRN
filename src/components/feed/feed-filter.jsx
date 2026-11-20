"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Filter } from "lucide-react";
import { Button } from "@/components/ui/button";

export function FeedFilter() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const q = searchParams.get("q");
  const currentCategory = searchParams.get("category");
  // with a search text the default order is relevance; otherwise newest first
  const defaultSort = q ? "relevance" : "recent";
  const currentSort = searchParams.get("sort") || defaultSort;

  const handleChange = (e) => {
    const sort = e.target.value;
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (currentCategory) params.set("category", currentCategory);
    if (sort !== defaultSort) params.set("sort", sort === "recent" ? "newest" : sort);
    const qs = params.toString();
    router.push(qs ? `/?${qs}` : "/");
  };

  return (
    <div className="relative inline-block">
      <Button variant="outline" size="sm" className="h-8 gap-2 w-[85px] pointer-events-none">
        <Filter className="h-4 w-4" />
        Filter
      </Button>
      <select
        value={currentSort === "newest" ? "recent" : currentSort}
        onChange={handleChange}
        className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
        title="Sort Feed"
        aria-label="Sort feed"
      >
        {q && <option value="relevance">Most Relevant</option>}
        <option value="recent">Most Recent</option>
        <option value="popular">Most Liked</option>
        <option value="comments">Most Discussed</option>
      </select>
    </div>
  );
}
