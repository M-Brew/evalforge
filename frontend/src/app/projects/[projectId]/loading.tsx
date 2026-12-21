import PageLoading from "@/components/common/PageLoading";

// Suspense fallback for every page under /projects/[projectId].
// These pages read the project ID with useParams(), which has
// no value while Next.js prerenders the route (cacheComponents),
// so the prerendered shell shows this until the URL is known.
export default function Loading() {
  return <PageLoading label="Loading project..." />;
}
