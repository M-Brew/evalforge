/**
 * What the delete endpoints' refusals mean, in words for the
 * user, and the client-side checks that disable a delete button
 * before the server would refuse it.
 */

import { ApiError } from "@/lib/api";
import { ExperimentStatus } from "@/lib/types";

export const ACTIVE_STATUSES: ExperimentStatus[] = ["queued", "running"];

/** An experiment that uses a dataset, from DATASET_IN_USE details. */
export type BlockingExperiment = {
  id: string;
  name: string;
  status: string;
};

export type DeleteFailure = {
  message: string;
  /** Experiments to delete first, when the server listed them. */
  experiments: BlockingExperiment[];
  /** More experiments than are listed. */
  moreExperiments: number;
};

function plural(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

function record(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null
    ? (value as Record<string, unknown>)
    : {};
}

/** The error body's details: ApiError keeps the whole body. */
function errorDetails(error: ApiError): Record<string, unknown> {
  return record(record(record(error.details).error).details);
}

export function describeDeleteFailure(error: unknown): DeleteFailure {
  const failure: DeleteFailure = {
    message:
      error instanceof Error ? error.message : "The delete failed.",
    experiments: [],
    moreExperiments: 0,
  };

  if (!(error instanceof ApiError)) {
    return failure;
  }

  const details = errorDetails(error);

  switch (error.code) {
    case "PROJECT_NOT_EMPTY": {
      const datasets = Number(details.dataset_count ?? 0);
      const experiments = Number(details.experiment_count ?? 0);
      const parts = [
        experiments ? plural(experiments, "experiment") : null,
        datasets ? plural(datasets, "dataset") : null,
      ].filter(Boolean);

      failure.message = `This project still has ${parts.join(
        " and "
      )}. Delete ${
        experiments && datasets
          ? "its experiments, then its datasets,"
          : "them"
      } first.`;
      break;
    }

    case "PROJECT_HAS_ACTIVE_EXPERIMENTS":
      failure.message = `This project has ${plural(
        Number(details.active_experiment_count ?? 0),
        "queued or running experiment"
      )}. Wait for them to finish.`;
      break;

    case "DATASET_IN_USE": {
      const listed = Array.isArray(details.experiments)
        ? (details.experiments as BlockingExperiment[])
        : [];
      const total = Number(details.experiment_count ?? listed.length);

      failure.message = `This dataset is used by ${plural(
        total,
        "experiment"
      )}. Delete ${total === 1 ? "it" : "them"} first.`;
      failure.experiments = listed;
      failure.moreExperiments = Math.max(0, total - listed.length);
      break;
    }

    case "EXPERIMENT_ACTIVE":
      failure.message = `This experiment is ${String(
        details.status ?? "running"
      )}. Wait for it to finish before deleting it.`;
      break;
  }

  return failure;
}

/** Why an experiment cannot be deleted now, or null. */
export function experimentDeleteBlocker(
  status: ExperimentStatus
): string | null {
  return ACTIVE_STATUSES.includes(status)
    ? `The experiment is ${status}. Wait for it to finish.`
    : null;
}

/** Why a project cannot be deleted now, or null. */
export function projectDeleteBlocker(
  datasetCount: number,
  experimentCount: number
): string | null {
  if (!datasetCount && !experimentCount) {
    return null;
  }

  const parts = [
    experimentCount ? plural(experimentCount, "experiment") : null,
    datasetCount ? plural(datasetCount, "dataset") : null,
  ].filter(Boolean);

  return `Delete the project's ${parts.join(" and ")} first.`;
}
