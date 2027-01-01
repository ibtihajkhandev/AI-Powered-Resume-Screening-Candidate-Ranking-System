import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { apiRequest, type JobListItem } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface JobActionsProps {
  job: JobListItem;
  onDeleted?: () => void;
}

function describeError(error: unknown): string {
  return error instanceof Error ? error.message : "The request failed.";
}

export function JobActions({ job, onDeleted }: JobActionsProps) {
  const { accessToken } = useAuth();
  const queryClient = useQueryClient();
  const [editOpen, setEditOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [title, setTitle] = useState(job.title);
  const [description, setDescription] = useState(job.description);
  const [skills, setSkills] = useState(job.required_skills.join(", "));
  const [editError, setEditError] = useState("");

  const invalidateJobs = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["jobs"] }),
      queryClient.invalidateQueries({ queryKey: ["job", job.id] }),
    ]);
  };

  const updateMutation = useMutation({
    mutationFn: () => {
      if (!accessToken) throw new Error("Your session has expired. Sign in again.");
      return apiRequest(
        `/jobs/${job.id}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            title,
            description,
            required_skills: skills
              .split(",")
              .map((skill) => skill.trim())
              .filter(Boolean),
          }),
        },
        accessToken,
      );
    },
    onSuccess: async () => {
      setEditError("");
      setEditOpen(false);
      await invalidateJobs();
    },
    onError: (error) => setEditError(describeError(error)),
  });

  const deleteMutation = useMutation({
    mutationFn: () => {
      if (!accessToken) throw new Error("Your session has expired. Sign in again.");
      return apiRequest<void>(
        `/jobs/${job.id}`,
        { method: "DELETE" },
        accessToken,
      );
    },
    onSuccess: async () => {
      await invalidateJobs();
      setDeleteOpen(false);
      onDeleted?.();
    },
  });

  function submitEdit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setEditError("");
    updateMutation.mutate();
  }

  function openEditDialog() {
    setTitle(job.title);
    setDescription(job.description);
    setSkills(job.required_skills.join(", "));
    setEditError("");
    setEditOpen(true);
  }

  function openDeleteDialog() {
    deleteMutation.reset();
    setDeleteOpen(true);
  }

  return (
    <>
      <div className="flex w-full flex-wrap gap-2 sm:w-auto">
        <Button className="flex-1 sm:flex-none" onClick={openEditDialog} type="button" variant="outline">
          Edit
        </Button>
        <Button
          className="flex-1 sm:flex-none"
          onClick={openDeleteDialog}
          type="button"
          variant="destructive"
        >
          Delete
        </Button>
      </div>

      {editOpen && (
        <Dialog
          description="Update the job details and required skills."
          onOpenChange={setEditOpen}
          open={editOpen}
          title="Edit job"
        >
          <form className="space-y-4" onSubmit={submitEdit}>
            <label className="block space-y-2 text-sm font-medium">
              Job title
              <Input
                autoFocus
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
            <label className="block space-y-2 text-sm font-medium">
              Required skills
              <Input
                onChange={(event) => setSkills(event.target.value)}
                placeholder="Python, SQL, React"
                value={skills}
              />
              <span className="block text-xs font-normal text-muted-foreground">
                Separate skills with commas.
              </span>
            </label>
            {editError && (
              <p className="text-sm text-destructive" role="alert">{editError}</p>
            )}
            <div className="flex justify-end gap-3">
              <Button
                disabled={updateMutation.isPending}
                onClick={() => setEditOpen(false)}
                type="button"
                variant="outline"
              >
                Cancel
              </Button>
              <Button disabled={updateMutation.isPending} type="submit">
                {updateMutation.isPending ? "Saving..." : "Save changes"}
              </Button>
            </div>
          </form>
        </Dialog>
      )}

      {deleteOpen && (
        <Dialog
          description={`This will delete "${job.title}" and its analyses. Interview history will be kept without the linked job.`}
          onOpenChange={setDeleteOpen}
          open={deleteOpen}
          title="Delete job?"
        >
          <div className="space-y-4">
            {deleteMutation.isError && (
              <p className="text-sm text-destructive" role="alert">
                {describeError(deleteMutation.error)}
              </p>
            )}
            <div className="flex justify-end gap-3">
              <Button
                disabled={deleteMutation.isPending}
                onClick={() => setDeleteOpen(false)}
                type="button"
                variant="outline"
              >
                Cancel
              </Button>
              <Button
                disabled={deleteMutation.isPending}
                onClick={() => deleteMutation.mutate()}
                type="button"
                variant="destructive"
              >
                {deleteMutation.isPending ? "Deleting..." : "Delete job"}
              </Button>
            </div>
          </div>
        </Dialog>
      )}
    </>
  );
}
