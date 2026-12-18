import { useContracts } from "@/actions/hooks/use-contracts";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const ALL_POLICIES = "__all__";

export function ContractPicker({
  contractId,
  onChange,
}: {
  contractId?: string;
  onChange: (contractId: string | undefined) => void;
}) {
  const { data: contracts } = useContracts({ limit: 100 });

  return (
    <Select
      value={contractId || ALL_POLICIES}
      onValueChange={(v) => onChange(v === ALL_POLICIES ? undefined : v)}
    >
      <SelectTrigger className="w-64 bg-card!" aria-label="Ask about">
        <SelectValue placeholder="All my contracts and the law" />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={ALL_POLICIES}>All my contracts and the law</SelectItem>
        {(contracts || []).map((c) => (
          <SelectItem key={c._id} value={c._id}>
            {c.file_name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
