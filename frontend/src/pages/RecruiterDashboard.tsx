import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { ResumeWorkspace } from "@/components/ResumeWorkspace";
import { JobActions } from "@/components/JobActions";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { apiRequest, type Job, type JobListItem } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const JOBS_QUERY_KEY = ["jobs"];

function describeError(error: unknown): string {
  return error instanceof Error ? error.message : "The request failed.";
}

export function RecruiterDashboard() {
  const { accessToken } = useAuth();
  const queryClient = useQueryClient();
  const [dialogOpen, setDialogOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [formError, setFormError] = useState("");

  const jobsQuery = useQuery({
    queryKey: JOBS_QUERY_KEY,
    queryFn: () => apiRequest<JobListItem[]>("/jobs", {}, accessToken ?? undefined),
    enabled: Boolean(accessToken),
  });

  const createJobMutation = useMutation({
    mutationFn: () => {
      if (!accessToken) throw new Error("Your session has expired. Sign in again.");
      return apiRequest<Job>(
        "/jobs",
        {
          method: "POST",
          body: JSON.stringify({ title, description }),
        },
        accessToken,
      );
    },
    onSuccess: async () => {
      setFormError("");
      setDialogOpen(false);
      setTitle("");
      setDescription("");
      await queryClient.invalidateQueries({ queryKey: JOBS_QUERY_KEY });
    },
    onError: (error) => setFormError(describeError(error)),
  });

  function submitJob(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError("");
    createJobMutation.mutate();
  }

  return (
    <>
      <section className="w-full min-w-0">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="mb-2 text-sm font-medium text-primary">Recruiter workspace</p>
            <h1 className="break-words text-3xl font-semibold tracking-tight">Job listings</h1>
            <p className="mt-2 text-sm text-muted-foreground">
              Create a job description, then rank uploaded resumes against it.
            </p>
          </div>
          <Button onClick={() => setDialogOpen(true)}>New Job</Button>
        </div>

        {jobsQuery.isPending ? (
          <p className="text-sm text-muted-foreground">Loading jobs...</p>
        ) : jobsQuery.isError ? (
          <p className="text-sm text-destructive" role="alert">
            {describeError(jobsQuery.error)}
          </p>
        ) : jobsQuery.data.length === 0 ? (
          <Card>
            <CardContent className="py-8 text-sm text-muted-foreground">
              No jobs yet. Create a job to start ranking candidates.
            </CardContent>
          </Card>
        ) : (
          <div className="grid w-full grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {jobsQuery.data.map((job) => (
              <Card key={job.id} className="flex min-w-0 w-full flex-col">
                <CardHeader>
                  <CardTitle className="break-words text-xl">{job.title}</CardTitle>
                  <CardDescription>
                    Created {new Date(job.created_at).toLocaleDateString()}
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex flex-1 flex-col">
                  <p className="mb-4 line-clamp-3 whitespace-pre-wrap text-sm text-muted-foreground">
                    {job.description}
                  </p>
                  <div className="mb-5 flex flex-wrap gap-2">
                    {job.required_skills.length ? (
                      job.required_skills.map((skill) => (
                        <span
                          key={skill}
                          className="rounded-full bg-secondary px-2.5 py-1 text-xs"
                        >
                          {skill}
                        </span>
                      ))
                    ) : (
                      <span className="text-xs text-muted-foreground">
                        No required skills detected
                      </span>
                    )}
                  </div>
                  <div className="mt-auto flex w-full flex-wrap items-center justify-between gap-3">
                    <JobActions job={job} />
                    <Link className={`${buttonVariants()} w-full sm:w-auto`} to={`/jobs/${job.id}`}>
                      Run Ranking
                    </Link>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </section>

      <ResumeWorkspace role="recruiter" />

      {dialogOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setDialogOpen(false);
          }}
        >
          <section
            aria-labelledby="new-job-title"
            aria-modal="true"
            className="w-full max-w-xl rounded-xl border bg-background p-6 shadow-xl"
            role="dialog"
          >
            <div className="mb-5">
              <h2 id="new-job-title" className="text-xl font-semibold">Create a job</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Required skills are extracted from the description.
              </p>
            </div>
            <form className="space-y-4" onSubmit={submitJob}>
              <label className="block space-y-2 text-sm font-medium">
                Job title
                <input
                  autoFocus
                  className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm font-normal outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  maxLength={200}
                  onChange={(event) => setTitle(event.target.value)}
                  required
                  value={title}
                />
              </label>
              <label className="block space-y-2 text-sm font-medium">
                Description
                <textarea
                  className="min-h-40 w-full resize-y rounded-md border border-input bg-background px-3 py-2 text-sm font-normal outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  maxLength={50000}
                  onChange={(event) => setDescription(event.target.value)}
                  required
                  value={description}
                />
              </label>
              {formError && (
                <p className="text-sm text-destructive" role="alert">{formError}</p>
              )}
              <div className="flex justify-end gap-3">
                <Button
                  onClick={() => setDialogOpen(false)}
                  type="button"
                  variant="outline"
                >
                  Cancel
                </Button>
                <Button disabled={createJobMutation.isPending} type="submit">
                  {createJobMutation.isPending ? "Creating..." : "Create job"}
                </Button>
              </div>
            </form>
          </section>
        </div>
      )}
    </>
  );
}
