import { useState } from "react";
import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseQueryResult,
} from "@tanstack/react-query";
import { useDropzone } from "react-dropzone";
import { Link, useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { ThemeToggle } from "@/components/ThemeToggle";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { apiRequest, type ResumeDetail, type ResumeListItem, type UserRole } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface ResumeWorkspaceProps {
  role: UserRole;
}

const RESUMES_QUERY_KEY = ["resumes"];
const MAX_FILES = 1;
const MAX_FILE_SIZE = 5 * 1024 * 1024;

function describeError(error: unknown): string {
  return error instanceof Error ? error.message : "The request failed.";
}

export function ResumeWorkspace({ role }: ResumeWorkspaceProps) {
  const { user, accessToken, logout } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState("");
  const [uploadWarning, setUploadWarning] = useState("");
  const [uploadMessage, setUploadMessage] = useState("");

  const resumesQuery = useQuery({
    queryKey: RESUMES_QUERY_KEY,
    queryFn: () => apiRequest<ResumeListItem[]>("/resumes", {}, accessToken ?? undefined),
    enabled: Boolean(user && accessToken),
  });

  const detailQuery = useQuery({
    queryKey: ["resume", selectedId],
    queryFn: () =>
      apiRequest<ResumeDetail>(`/resumes/${selectedId}`, {}, accessToken ?? undefined),
    enabled: Boolean(selectedId && accessToken),
  });

  const uploadMutation = useMutation({
    mutationFn: async (files: File[]) => {
      if (!accessToken) throw new Error("Your session has expired. Sign in again.");
      const body = new FormData();
      files.forEach((file) => body.append("files", file));
      return apiRequest<ResumeListItem[]>(
        "/resumes/upload",
        { method: "POST", body },
        accessToken,
      );
    },
    onSuccess: async (createdResumes) => {
      setUploadError("");
      setUploadMessage(
        `${createdResumes.length} resume${createdResumes.length === 1 ? "" : "s"} processed.`,
      );
      await queryClient.invalidateQueries({ queryKey: RESUMES_QUERY_KEY });
      if (createdResumes[0]) setSelectedId(createdResumes[0].id);
    },
    onError: (error) => {
      setUploadMessage("");
      setUploadError(describeError(error));
    },
  });

  const dropzone = useDropzone({
    accept: { "application/pdf": [".pdf"] },
    maxSize: MAX_FILE_SIZE,
    maxFiles: MAX_FILES,
    disabled: uploadMutation.isPending,
    onDrop: (acceptedFiles, fileRejections) => {
      setUploadMessage("");
      setUploadError("");

      const invalidFiles = fileRejections.map(({ file, errors }) => {
        const reasons = errors.map((error) => {
          if (error.code === "file-too-large") return "over 5 MB";
          if (error.code === "file-invalid-type") return "not a PDF";
          if (error.code === "too-many-files") return "over the 1-file limit";
          return error.message;
        });
        return `${file.name} (${reasons.join(", ")})`;
      });
      const validFiles = acceptedFiles.filter((file) => {
        const valid = file.name.toLowerCase().endsWith(".pdf") && file.size <= MAX_FILE_SIZE;
        if (!valid) {
          invalidFiles.push(
            `${file.name} (${
              file.size > MAX_FILE_SIZE ? "over 5 MB" : "not a PDF"
            })`,
          );
        }
        return valid;
      });
      const filesToUpload = validFiles.slice(0, MAX_FILES);
      validFiles.slice(MAX_FILES).forEach((file) => {
        invalidFiles.push(`${file.name} (over the 1-file limit)`);
      });

      setUploadWarning(
        invalidFiles.length
          ? `Skipped: ${invalidFiles.join(", ")}. Max 5 MB per PDF. Valid PDFs will be uploaded.`
          : "",
      );
      if (filesToUpload.length > 0) uploadMutation.mutate(filesToUpload);
    },
  });

  async function handleLogout() {
    try {
      await logout();
      navigate("/login", { replace: true });
    } catch (error) {
      navigate("/login", {
        replace: true,
        state: {
          notice: `Your local session was cleared, but Supabase sign-out failed: ${describeError(error)}`,
        },
      });
    }
  }

  const title = role === "recruiter" ? "Recruiter dashboard" : "Candidate dashboard";
  const uploadDescription =
    role === "recruiter"
      ? "Upload candidate resumes to extract contact details, skills, education, and experience."
      : "Upload a PDF resume to extract and review your profile information.";

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-7xl flex-col px-4 py-8">
      <header className="flex items-center justify-between border-b pb-5">
        <div>
          <p className="text-sm font-semibold text-primary">Resume Match</p>
          <p className="text-sm text-muted-foreground">{user?.email}</p>
        </div>
        <div className="flex items-center gap-3">
          <ThemeToggle />
          {role === "candidate" && (
            <Link className="text-sm font-medium text-primary hover:underline" to="/interview">
              Interview
            </Link>
          )}
          <Button type="button" variant="outline" onClick={handleLogout}>Sign out</Button>
        </div>
      </header>

      <section className="py-8">
        <p className="mb-2 text-sm font-medium capitalize text-primary">{role} workspace</p>
        <h1 className="text-3xl font-semibold tracking-tight">{title}</h1>
      </section>

      <Card>
        <CardHeader>
          <CardTitle>Upload resumes</CardTitle>
          <CardDescription>{uploadDescription}</CardDescription>
        </CardHeader>
        <CardContent>
          <div
            {...dropzone.getRootProps()}
            className={`cursor-pointer rounded-xl border-2 border-dashed p-8 text-center transition-colors ${
              dropzone.isDragReject
                ? "border-destructive bg-destructive/5"
                : dropzone.isDragAccept
                  ? "border-primary bg-primary/5"
                  : "border-input hover:border-primary/60"
            } ${dropzone.isDragActive ? "bg-primary/5" : ""} ${
              uploadMutation.isPending ? "cursor-wait opacity-70" : ""
            }`}
          >
            <input {...dropzone.getInputProps()} />
            {uploadMutation.isPending ? (
              <div role="status">
                <p className="font-medium">Processing resumes...</p>
                <p className="mt-1 text-sm text-muted-foreground">
                  Extracting resume text and saving {uploadMutation.variables?.length ?? 0} file(s).
                </p>
              </div>
            ) : dropzone.isDragActive ? (
              <p className="font-medium">Drop the PDF files here</p>
            ) : (
              <>
                <p className="font-medium">Drag and drop PDF resumes here</p>
                <p className="mt-1 text-sm text-muted-foreground">
                  or click to browse
                </p>
              </>
            )}
          </div>
          <p className="mt-2 text-sm text-muted-foreground">
            PDF only, max 5 MB each, up to 1 file
          </p>
          {uploadWarning && (
            <p
              className="mt-3 text-sm text-amber-800 dark:text-amber-300"
              role="status"
            >
              {uploadWarning}
            </p>
          )}
          {uploadError && (
            <p className="mt-3 text-sm text-destructive" role="alert">{uploadError}</p>
          )}
          {uploadMessage && (
            <p className="mt-3 text-sm text-primary" role="status">{uploadMessage}</p>
          )}
        </CardContent>
      </Card>

      <section className="mt-8 grid gap-6 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,0.8fr)]">
        <Card>
          <CardHeader>
            <CardTitle>Your resumes</CardTitle>
            <CardDescription>
              {resumesQuery.data?.length ?? 0} uploaded resume(s)
            </CardDescription>
          </CardHeader>
          <CardContent>
            {resumesQuery.isPending ? (
              <p className="text-sm text-muted-foreground">Loading resumes...</p>
            ) : resumesQuery.isError ? (
              <p className="text-sm text-destructive" role="alert">
                {describeError(resumesQuery.error)}
              </p>
            ) : resumesQuery.data.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No resumes yet. Upload a PDF to get started.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[36rem] text-left text-sm">
                  <thead>
                    <tr className="border-b text-muted-foreground">
                      <th className="pb-3 pr-4 font-medium">Name</th>
                      <th className="pb-3 pr-4 font-medium">Email</th>
                      <th className="pb-3 pr-4 font-medium">Skills</th>
                      <th className="pb-3 font-medium">Uploaded</th>
                    </tr>
                  </thead>
                  <tbody>
                    {resumesQuery.data.map((resume) => (
                      <ResumeRow
                        key={resume.id}
                        resume={resume}
                        selected={resume.id === selectedId}
                        onSelect={() => setSelectedId(resume.id)}
                      />
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>

        <ResumeDetails query={detailQuery} selectedId={selectedId} />
      </section>
    </main>
  );
}

function ResumeRow({
  resume,
  selected,
  onSelect,
}: {
  resume: ResumeListItem;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <tr
      className={`cursor-pointer border-b last:border-0 ${selected ? "bg-primary/5" : ""}`}
      onClick={onSelect}
    >
      <td className="py-3 pr-4">
        <button className="text-left font-medium hover:text-primary" onClick={onSelect}>
          <span className="block">{resume.name}</span>
          <span className="block max-w-48 truncate text-xs font-normal text-muted-foreground">
            {resume.original_filename}
          </span>
        </button>
      </td>
      <td className="py-3 pr-4 text-muted-foreground">{resume.email ?? "Not found"}</td>
      <td className="py-3 pr-4">{resume.skills.length}</td>
      <td className="py-3 text-muted-foreground">
        {new Date(resume.created_at).toLocaleDateString()}
      </td>
    </tr>
  );
}

function ResumeDetails({
  query,
  selectedId,
}: {
  query: UseQueryResult<ResumeDetail, Error>;
  selectedId: string | null;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Resume details</CardTitle>
        <CardDescription>Extracted information from the selected PDF.</CardDescription>
      </CardHeader>
      <CardContent>
        {!selectedId ? (
          <p className="text-sm text-muted-foreground">Select a resume to view its details.</p>
        ) : query.isPending ? (
          <p className="text-sm text-muted-foreground">Loading resume details...</p>
        ) : query.isError ? (
          <p className="text-sm text-destructive" role="alert">{describeError(query.error)}</p>
        ) : (
          <div className="space-y-4 text-sm">
            <Detail label="Candidate" value={query.data.name} />
            <Detail label="Email" value={query.data.email ?? "Not found"} />
            <Detail label="Phone" value={query.data.phone ?? "Not found"} />
            <Detail label="Experience" value={query.data.experience} />
            <Detail
              label="Education"
              value={query.data.education.length ? query.data.education.join(", ") : "Not detected"}
            />
            <div>
              <p className="mb-2 font-medium">Skills</p>
              {query.data.skills.length ? (
                <div className="flex flex-wrap gap-2">
                  {query.data.skills.map((skill) => (
                    <span key={skill} className="rounded-full bg-secondary px-2.5 py-1 text-xs">
                      {skill}
                    </span>
                  ))}
                </div>
              ) : (
                <p className="text-muted-foreground">No listed skills detected.</p>
              )}
            </div>
            <details>
              <summary className="cursor-pointer font-medium">Extracted text</summary>
              <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap rounded-md bg-secondary p-3 text-xs">
                {query.data.raw_text}
              </pre>
            </details>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="font-medium">{label}</p>
      <p className="break-words text-muted-foreground">{value}</p>
    </div>
  );
}
