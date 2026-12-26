import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";

import { JobActions } from "@/components/JobActions";
import { Button } from "@/components/ui/button";
import { ThemeToggle } from "@/components/ThemeToggle";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import {
  apiRequest,
  type AnalysisResult,
  type AnalysisSuggestionsResponse,
  type Job,
  type ResumeListItem,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

function describeError(error: unknown): string {
  return error instanceof Error ? error.message : "The request failed.";
}

function formatPercent(score: number): string {
  return `${(score * 100).toFixed(1)}%`;
}

function scoreColor(score: number): string {
  if (score >= 0.7) return "text-green-700 dark:text-green-400";
  if (score >= 0.4) return "text-yellow-700 dark:text-yellow-400";
  return "text-red-700 dark:text-red-400";
}

export function JobDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { accessToken } = useAuth();
  const queryClient = useQueryClient();
  const [selectedResumeIds, setSelectedResumeIds] = useState<string[]>([]);
  const [runError, setRunError] = useState("");
  const [selectedAnalysisId, setSelectedAnalysisId] = useState<string | null>(null);
  const [suggestionsOpen, setSuggestionsOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState("");

  const jobQuery = useQuery({
    queryKey: ["job", id],
    queryFn: () => apiRequest<Job>(`/jobs/${id}`, {}, accessToken ?? undefined),
    enabled: Boolean(id && accessToken),
  });
  const resumesQuery = useQuery({
    queryKey: ["resumes"],
    queryFn: () => apiRequest<ResumeListItem[]>("/resumes", {}, accessToken ?? undefined),
    enabled: Boolean(accessToken),
  });
  const analysesQuery = useQuery({
    queryKey: ["analyses", id],
    queryFn: () =>
      apiRequest<AnalysisResult[]>(`/analyses/job/${id}`, {}, accessToken ?? undefined),
    enabled: Boolean(id && accessToken),
  });
  const suggestionsQuery = useQuery({
    queryKey: ["analysis-suggestions", selectedAnalysisId],
    queryFn: () => {
      if (!selectedAnalysisId || !accessToken) {
        throw new Error("The analysis could not be identified.");
      }
      return apiRequest<AnalysisSuggestionsResponse>(
        `/analyses/${selectedAnalysisId}/suggestions`,
        { method: "POST" },
        accessToken,
      );
    },
    enabled: Boolean(suggestionsOpen && selectedAnalysisId && accessToken),
    staleTime: Infinity,
    gcTime: Infinity,
    retry: false,
  });

  const analysisMutation = useMutation({
    mutationFn: () => {
      if (!accessToken) throw new Error("Your session has expired. Sign in again.");
      if (!id) throw new Error("The job could not be identified.");
      return apiRequest<AnalysisResult[]>(
        "/analyses/run",
        {
          method: "POST",
          body: JSON.stringify({ job_id: id, resume_ids: selectedResumeIds }),
        },
        accessToken,
      );
    },
    onSuccess: async () => {
      setRunError("");
      await queryClient.invalidateQueries({ queryKey: ["analyses", id] });
    },
    onError: (error) => setRunError(describeError(error)),
  });

  function toggleResume(resumeId: string) {
    setSelectedResumeIds((selected) =>
      selected.includes(resumeId)
        ? selected.filter((item) => item !== resumeId)
        : [...selected, resumeId],
    );
  }

  function openSuggestions(analysisId: string | null | undefined) {
    if (!analysisId) return;
    setSelectedAnalysisId(analysisId);
    setCopied(false);
    setCopyError("");
    setSuggestionsOpen(true);
  }

  async function copyRewrittenBullets() {
    const bullets = suggestionsQuery.data?.suggestions.rewritten_bullet_points;
    if (!bullets?.length) return;
    try {
      await navigator.clipboard.writeText(bullets.map((bullet) => `• ${bullet}`).join("\n"));
      setCopied(true);
      setCopyError("");
    } catch {
      setCopied(false);
      setCopyError("Could not copy to clipboard. Select and copy the text instead.");
    }
  }

  const jobLoadError = jobQuery.error;
  const resumeLoadError = resumesQuery.error;
  const analysisLoadError = analysesQuery.error;

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-7xl flex-col px-4 py-8">
      <header className="mb-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <Link className="text-sm font-medium text-primary hover:underline" to="/recruiter">
            &larr; Back to jobs
          </Link>
          {!jobQuery.isPending && !jobQuery.isError && (
            <JobActions
              job={jobQuery.data}
              onDeleted={() => navigate("/recruiter", { replace: true })}
            />
          )}
          <ThemeToggle />
        </div>
        {jobQuery.isPending ? (
          <p className="mt-5 text-sm text-muted-foreground">Loading job...</p>
        ) : jobQuery.isError ? (
          <p className="mt-5 text-sm text-destructive" role="alert">
            {describeError(jobLoadError)}
          </p>
        ) : (
          <>
            <p className="mb-2 mt-5 text-sm font-medium text-primary">Job ranking</p>
            <h1 className="text-3xl font-semibold tracking-tight">{jobQuery.data.title}</h1>
            <p className="mt-3 whitespace-pre-wrap text-sm text-muted-foreground">
              {jobQuery.data.description}
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              {jobQuery.data.required_skills.map((skill) => (
                <span key={skill} className="rounded-full bg-secondary px-2.5 py-1 text-xs">
                  {skill}
                </span>
              ))}
            </div>
          </>
        )}
      </header>

      <section className="grid gap-6 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
        <Card>
          <CardHeader>
            <CardTitle>Select Resumes</CardTitle>
            <CardDescription>
              Choose resumes uploaded to your recruiter account.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {resumesQuery.isPending ? (
              <p className="text-sm text-muted-foreground">Loading resumes...</p>
            ) : resumesQuery.isError ? (
              <p className="text-sm text-destructive" role="alert">
                {describeError(resumeLoadError)}
              </p>
            ) : resumesQuery.data.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No resumes found. Upload resumes from the{" "}
                <Link className="text-primary underline" to="/recruiter">recruiter dashboard</Link>.
              </p>
            ) : (
              <div className="max-h-96 space-y-2 overflow-y-auto">
                {resumesQuery.data.map((resume) => (
                  <label
                    key={resume.id}
                    className="flex cursor-pointer items-start gap-3 rounded-lg border p-3 hover:bg-secondary/50"
                  >
                    <input
                      checked={selectedResumeIds.includes(resume.id)}
                      className="mt-1"
                      onChange={() => toggleResume(resume.id)}
                      type="checkbox"
                    />
                    <span className="min-w-0">
                      <span className="block truncate text-sm font-medium">{resume.name}</span>
                      <span className="block truncate text-xs text-muted-foreground">
                        {resume.original_filename} · {resume.skills.length} skills
                      </span>
                    </span>
                  </label>
                ))}
              </div>
            )}
            {runError && (
              <p className="mt-3 text-sm text-destructive" role="alert">{runError}</p>
            )}
            <Button
              className="mt-4 w-full"
              disabled={
                selectedResumeIds.length === 0 ||
                analysisMutation.isPending ||
                resumesQuery.isPending ||
                resumesQuery.isError ||
                jobQuery.isPending ||
                jobQuery.isError
              }
              onClick={() => analysisMutation.mutate()}
            >
              {analysisMutation.isPending ? "Analyzing resumes..." : "Run Analysis"}
            </Button>
            {analysisMutation.isPending && (
              <p className="mt-2 text-center text-xs text-muted-foreground" role="status">
                Calculating rankings. This may take a few moments.
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Ranked candidates</CardTitle>
            <CardDescription>
              Match scores combine semantic similarity (60%) and skill overlap (40%).
            </CardDescription>
          </CardHeader>
          <CardContent>
            {analysesQuery.isPending ? (
              <p className="text-sm text-muted-foreground">Loading saved rankings...</p>
            ) : analysesQuery.isError ? (
              <p className="text-sm text-destructive" role="alert">
                {describeError(analysisLoadError)}
              </p>
            ) : analysesQuery.data.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No rankings yet. Select resumes and run an analysis.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[44rem] text-left text-sm">
                  <thead>
                    <tr className="border-b text-muted-foreground">
                      <th className="pb-3 pr-3 font-medium">Rank</th>
                      <th className="pb-3 pr-3 font-medium">Candidate</th>
                      <th className="pb-3 pr-3 font-medium">Match</th>
                      <th className="pb-3 pr-3 font-medium">Semantic</th>
                      <th className="pb-3 pr-3 font-medium">Skills</th>
                      <th className="pb-3 font-medium">Skill gaps</th>
                      <th className="pb-3 pl-4 font-medium">AI suggestions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {analysesQuery.data.map((analysis, index) => (
                      <tr key={analysis.resume_id} className="border-b last:border-0">
                        <td className="py-3 pr-3">{index + 1}</td>
                        <td className="py-3 pr-3 font-medium">{analysis.resume_name}</td>
                        <td className={`py-3 pr-3 font-semibold ${scoreColor(analysis.final_score)}`}>
                          {formatPercent(analysis.final_score)}
                        </td>
                        <td className="py-3 pr-3">{formatPercent(analysis.semantic_score)}</td>
                        <td className="py-3 pr-3">{formatPercent(analysis.skill_score)}</td>
                        <td className="py-3">
                          <div className="flex flex-wrap gap-1">
                            {analysis.skill_gaps.length ? (
                              analysis.skill_gaps.map((skill) => (
                                <span
                                  key={skill}
                                  className="rounded-full bg-red-100 px-2 py-0.5 text-xs text-red-700 dark:bg-red-950/40 dark:text-red-300"
                                >
                                  {skill}
                                </span>
                              ))
                            ) : (
                              <span className="text-xs text-muted-foreground">None</span>
                            )}
                          </div>
                        </td>
                        <td className="py-3 pl-4">
                          <Button
                            disabled={!analysis.id}
                            onClick={() => openSuggestions(analysis.id)}
                            size="sm"
                            type="button"
                            variant="outline"
                          >
                            View AI Analysis
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      </section>

      <Dialog
        description="AI-generated, resume-specific feedback and skill-gap context."
        onOpenChange={setSuggestionsOpen}
        open={suggestionsOpen}
        title="Resume AI Analysis"
      >
        {suggestionsQuery.isPending ? (
          <div aria-label="Generating AI analysis" className="animate-pulse space-y-5" role="status">
            <div className="h-16 rounded-lg bg-secondary" />
            <div className="h-24 rounded-lg bg-secondary" />
            <div className="h-20 rounded-lg bg-secondary" />
            <div className="h-24 rounded-lg bg-secondary" />
          </div>
        ) : suggestionsQuery.isError ? (
          <div className="space-y-3">
            <p className="text-sm text-destructive" role="alert">
              {describeError(suggestionsQuery.error)}
            </p>
            <Button onClick={() => void suggestionsQuery.refetch()} type="button" variant="outline">
              Try again
            </Button>
          </div>
        ) : suggestionsQuery.data ? (
          <div className="space-y-6">
            <section className="rounded-lg border border-blue-200 bg-blue-50 p-4 dark:border-blue-900 dark:bg-blue-950/40">
              <h3 className="text-sm font-semibold text-blue-950 dark:text-blue-100">Skill gap explanation</h3>
              <p className="mt-1 text-sm text-blue-900 dark:text-blue-200">
                {suggestionsQuery.data.skill_gap_explanation}
              </p>
            </section>

            <section>
              <h3 className="font-semibold">Strengths</h3>
              {suggestionsQuery.data.suggestions.strengths.length ? (
                <ul className="mt-2 space-y-2">
                  {suggestionsQuery.data.suggestions.strengths.map((item, index) => (
                    <li className="flex gap-2 text-sm text-green-800 dark:text-green-300" key={`${index}-${item}`}>
                      <span aria-hidden="true">✓</span><span>{item}</span>
                    </li>
                  ))}
                </ul>
              ) : <p className="mt-2 text-sm text-muted-foreground">No strengths were returned.</p>}
            </section>

            <section>
              <h3 className="font-semibold">Weaknesses</h3>
              {suggestionsQuery.data.suggestions.weaknesses.length ? (
                <ul className="mt-2 list-inside list-disc space-y-1 text-sm text-amber-800 dark:text-amber-300">
                  {suggestionsQuery.data.suggestions.weaknesses.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              ) : <p className="mt-2 text-sm text-muted-foreground">No weaknesses were returned.</p>}
            </section>

            <section>
              <h3 className="font-semibold">Improvement suggestions</h3>
              {suggestionsQuery.data.suggestions.improvement_suggestions.length ? (
                <ol className="mt-2 list-inside list-decimal space-y-2 text-sm">
                  {suggestionsQuery.data.suggestions.improvement_suggestions.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ol>
              ) : <p className="mt-2 text-sm text-muted-foreground">No suggestions were returned.</p>}
            </section>

            <section>
              <h3 className="font-semibold">Missing keywords</h3>
              <div className="mt-2 flex flex-wrap gap-2">
                {suggestionsQuery.data.suggestions.missing_keywords.length ? (
                  suggestionsQuery.data.suggestions.missing_keywords.map((keyword) => (
                    <span
                      className="rounded-full bg-secondary px-2.5 py-1 text-xs"
                      key={keyword}
                    >
                      {keyword}
                    </span>
                  ))
                ) : <p className="text-sm text-muted-foreground">No missing keywords suggested.</p>}
              </div>
            </section>

            <section>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-semibold">Rewritten bullet points</h3>
                <Button
                  disabled={!suggestionsQuery.data.suggestions.rewritten_bullet_points.length}
                  onClick={() => void copyRewrittenBullets()}
                  size="sm"
                  type="button"
                  variant="outline"
                >
                  {copied ? "Copied" : "Copy bullets"}
                </Button>
              </div>
              {suggestionsQuery.data.suggestions.rewritten_bullet_points.length ? (
                <pre className="mt-2 overflow-x-auto whitespace-pre-wrap rounded-lg bg-slate-950 p-4 text-sm text-slate-50">
                  {suggestionsQuery.data.suggestions.rewritten_bullet_points
                    .map((bullet) => `• ${bullet}`)
                    .join("\n")}
                </pre>
              ) : <p className="mt-2 text-sm text-muted-foreground">No rewritten bullets were returned.</p>}
              {copyError && <p className="mt-2 text-sm text-destructive" role="alert">{copyError}</p>}
            </section>
          </div>
        ) : null}
      </Dialog>
    </main>
  );
}
