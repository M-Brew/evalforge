import PageLoading from "@/components/common/PageLoading";

// Suspense fallback for /experiments/[experimentId]. The page
// reads the experiment ID with useParams(), which has no value
// while Next.js prerenders the route (cacheComponents), so the
// prerendered shell shows this until the URL is known.
export default function Loading() {
  return <PageLoading label="Loading experiment..." />;
}
