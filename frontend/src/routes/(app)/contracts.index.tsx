import { useHeader } from "@/stores/header";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useState } from "react";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { CircleNotchIcon, MagnifyingGlassIcon } from "@phosphor-icons/react";
import { format } from "date-fns";
import { useInfiniteContracts } from "@/actions/hooks/use-contracts";
import { ContractStatus, type ContractDocument } from "@/actions/contracts";
import { humanize } from "@/lib/format";
import { getStatusColor, getStatusLabel, isTreated } from "@/lib/contract-status";
import { motion } from "motion/react";
import { Button } from "@/components/ui/button";

type ProcessingStep = "all" | "pending" | "completed" | "discarded";
type TreatmentFilter = "all" | "treated" | "untreated";

type ContractsSearch = { step?: ProcessingStep; treatment?: TreatmentFilter };

const STEPS: ProcessingStep[] = ["all", "pending", "completed", "discarded"];
const TREATMENTS: TreatmentFilter[] = ["all", "treated", "untreated"];

export const Route = createFileRoute("/(app)/contracts/" as any)({
  // ?step=…&treatment=… so the dashboard's figures open the matching list
  validateSearch: (search: Record<string, unknown>): ContractsSearch => ({
    step: STEPS.includes(search.step as ProcessingStep) ? (search.step as ProcessingStep) : undefined,
    treatment: TREATMENTS.includes(search.treatment as TreatmentFilter)
      ? (search.treatment as TreatmentFilter)
      : undefined,
  }),
  component: RouteComponent,
});

// Critical and high findings stop the check from recommending approval
// (compliance_score.recommend), so they are counted apart from the rest.
function FindingsCell({ contract }: { contract: ContractDocument }) {
  if (!isTreated(contract)) return <span className="text-muted-foreground">Not checked</span>;
  const risks = contract.risks || [];
  if (risks.length === 0) return <span className="text-muted-foreground">None</span>;
  const count = (s: string) => risks.filter((r) => r.severity?.toLowerCase() === s).length;
  const critical = count("critical");
  const high = count("high");
  const other = risks.length - critical - high;
  return (
    <span className="flex flex-wrap items-center gap-1.5 tabular-nums">
      {critical > 0 && (
        <span className="px-1.5 py-0.5 rounded text-xs font-medium bg-red-500/10 text-red-700">
          {critical} critical
        </span>
      )}
      {high > 0 && (
        <span className="px-1.5 py-0.5 rounded text-xs font-medium bg-orange-500/10 text-orange-700">
          {high} high
        </span>
      )}
      {other > 0 && <span className="text-xs text-muted-foreground">{other} other</span>}
    </span>
  );
}

function RouteComponent() {
  useHeader("Contracts");
  const search = Route.useSearch() as ContractsSearch;
  const [searchQuery, setSearchQuery] = useState("");
  const [dateFilter, setDateFilter] = useState("");
  const [processingStep, setProcessingStep] = useState<ProcessingStep>(search.step ?? "all");
  const [treatmentFilter, setTreatmentFilter] = useState<TreatmentFilter>(search.treatment ?? "all");

  const {
    data,
    isLoading,
    error,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useInfiniteContracts();

  // Flatten all pages into a single array
  const contracts = data?.pages.flat() || [];

  const filteredContracts = contracts.filter((contract) => {
    const matchesSearch = contract.file_name
      .toLowerCase()
      .includes(searchQuery.toLowerCase());
    const matchesDate =
      !dateFilter || contract.created_at.startsWith(dateFilter);

    let matchesStatus = true;
    if (processingStep !== "all") {
      if (processingStep === "pending") {
        matchesStatus =
          contract.status === ContractStatus.DRAFT ||
          contract.status === ContractStatus.UNDER_REVIEW;
      } else if (processingStep === "completed") {
        matchesStatus =
          contract.status === ContractStatus.APPROVED ||
          contract.status === ContractStatus.SIGNED;
      } else if (processingStep === "discarded") {
        matchesStatus = contract.status === ContractStatus.REJECTED;
      }
    }

    let matchesTreatment = true;
    if (treatmentFilter === "treated") matchesTreatment = isTreated(contract);
    if (treatmentFilter === "untreated") matchesTreatment = !isTreated(contract);

    return matchesSearch && matchesDate && matchesStatus && matchesTreatment;
  });

  return (
    <div className="space-y-4">
      {/* Filters */}
      <div className="flex flex-col sm:flex-row gap-4">
        <div className="relative flex-1">
          <MagnifyingGlassIcon className="absolute left-3 top-1/2 -translate-y-1/2 size-4 text-muted-foreground" />
          <Input
            placeholder="Search by file name"
            aria-label="Search by file name"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="pl-9"
          />
        </div>
        <Input
          type="date"
          value={dateFilter}
          onChange={(e) => setDateFilter(e.target.value)}
          aria-label="Uploaded on"
          title="Uploaded on"
          className="w-full sm:w-auto"
        />
        <Select
          value={processingStep}
          onValueChange={(value) => setProcessingStep(value as ProcessingStep)}
        >
          <SelectTrigger className="w-full sm:w-[190px]" aria-label="Status">
            <SelectValue placeholder="Status" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Any status</SelectItem>
            <SelectItem value="pending">Draft or under review</SelectItem>
            <SelectItem value="completed">Approved or signed</SelectItem>
            <SelectItem value="discarded">Rejected</SelectItem>
          </SelectContent>
        </Select>
        <Select
          value={treatmentFilter}
          onValueChange={(value) => setTreatmentFilter(value as TreatmentFilter)}
        >
          <SelectTrigger className="w-full sm:w-[170px]" aria-label="Treatment">
            <SelectValue placeholder="Treatment" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Treated or not</SelectItem>
            <SelectItem value="treated">Treated</SelectItem>
            <SelectItem value="untreated">Untreated</SelectItem>
          </SelectContent>
        </Select>
      </div>
      {/* Table */}
      <div className="border rounded-xl shadow-island bg-card overflow-hidden min-h-[calc(90vh-5rem)]">
        {isLoading && (
          <div className="flex items-center justify-center py-12">
            <CircleNotchIcon className="size-6 animate-spin text-muted-foreground" />
          </div>
        )}

        {error && (
          <div className="text-center py-12 text-destructive">
            Failed to load contracts
          </div>
        )}

        {!isLoading && !error && (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b bg-muted/60">
                  <th className="text-left p-4 font-medium text-sm text-muted-foreground whitespace-nowrap w-12">
                    #
                  </th>
                  <th className="text-left p-4 font-medium text-sm text-muted-foreground whitespace-nowrap">
                    File name
                  </th>
                  <th className="text-left p-4 font-medium text-sm text-muted-foreground whitespace-nowrap">
                    Category
                  </th>
                  <th className="text-left p-4 font-medium text-sm text-muted-foreground whitespace-nowrap">
                    Status
                  </th>
                  <th className="text-left p-4 font-medium text-sm text-muted-foreground whitespace-nowrap">
                    Treatment
                  </th>
                  <th className="text-left p-4 font-medium text-sm text-muted-foreground whitespace-nowrap">
                    Findings
                  </th>
                  <th className="text-left p-4 font-medium text-sm text-muted-foreground whitespace-nowrap">
                    Uploaded
                  </th>
                  <th className="text-left p-4 font-medium text-sm text-muted-foreground whitespace-nowrap">
                    Version
                  </th>
                </tr>
              </thead>
              <tbody>
                {filteredContracts
                  .sort(
                    (a, b) =>
                      new Date(b.created_at).getTime() -
                      new Date(a.created_at).getTime()
                  )
                  .map((contract, index) => (
                    <motion.tr
                      initial={{ opacity: 0, x: 5 }}
                      animate={{ opacity: 1, x: 0 }}
                      transition={{ duration: 0.2, delay: index * 0.04 }}
                      key={contract._id}
                      className={`transition-colors ${
                        index % 2 === 0
                          ? "bg-card"
                          : "bg-muted/50 hover:bg-muted/60"
                      }`}
                    >
                      <td className="p-4 text-sm font-medium text-muted-foreground">
                        {index + 1}
                      </td>
                      <td className="p-4 text-sm font-medium">
                        <Link
                          to="/contracts/$id"
                          params={{ id: contract._id }}
                          className="hover:underline"
                        >
                          {contract.file_name}
                        </Link>
                      </td>
                      <td className="p-4 text-sm text-muted-foreground">
                        {humanize(contract.category) || "—"}
                      </td>
                      <td className="p-4 text-sm">
                        <span
                          className={`px-2 py-1 rounded-md text-xs font-medium ${getStatusColor(
                            contract.status
                          )}`}
                        >
                          {getStatusLabel(contract.status)}
                        </span>
                      </td>
                      <td className="p-4 text-sm">
                        <span
                          className={`px-2 py-1 rounded-md text-xs font-medium ${
                            isTreated(contract)
                              ? "bg-green-500/10 text-green-600"
                              : "bg-gray-500/10 text-gray-600"
                          }`}
                        >
                          {isTreated(contract) ? "Treated" : "Untreated"}
                        </span>
                      </td>
                      <td className="p-4 text-sm">
                        <FindingsCell contract={contract} />
                      </td>
                      <td className="p-4 text-sm whitespace-nowrap tabular-nums">
                        {format(
                          new Date(contract.created_at),
                          "d MMM yyyy, HH:mm"
                        )}
                      </td>
                      <td className="p-4 text-sm font-medium">
                        Version {contract.version}
                      </td>
                    </motion.tr>
                  ))}
              </tbody>
            </table>
          </div>
        )}

        {!isLoading && !error && filteredContracts.length === 0 && (
          <div className="text-center py-12 text-muted-foreground">
            No contracts match these filters.
          </div>
        )}
      </div>

      {/* Load More Button */}
      {hasNextPage && (
        <div className="flex justify-center mt-6">
          <Button
            onClick={() => fetchNextPage()}
            disabled={isFetchingNextPage}
            variant="outline"
          >
            {isFetchingNextPage ? (
              <>
                <CircleNotchIcon className="size-4 mr-2 animate-spin" />
                Loading…
              </>
            ) : (
              "Load more"
            )}
          </Button>
        </div>
      )}
    </div>
  );
}
