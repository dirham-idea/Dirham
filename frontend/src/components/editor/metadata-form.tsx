import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import { BrainIcon, ClockCounterClockwiseIcon, RobotIcon } from "@phosphor-icons/react";

interface DraftMetadata {
  title: string;
  category: string;
}

interface MetadataFormProps {
  metadata: DraftMetadata;
  onMetadataChange: (metadata: DraftMetadata) => void;
  onTemplatesClick: () => void;
  showSuggestions: boolean;
  onShowSuggestionsChange: (showSuggestions: boolean) => void;
}

export function MetadataForm({
  metadata,
  onMetadataChange,
  onTemplatesClick,
  showSuggestions,
  onShowSuggestionsChange,
}: MetadataFormProps) {
  return (
    <div className="p-4 border rounded-xl shadow-island bg-card">
      <div className="mb-3">
        <h3 className="font-title font-bold text-lg flex items-center gap-2">
          Contract Details
        </h3>
        <p className="text-xs text-muted-foreground mb-3">
          Enter the details of the contract you are drafting.
        </p>
      </div>
      {/* A column, like the drafting form beside the contract's sheet. */}
      <div className="flex flex-col gap-3">
        <Input
          placeholder="Contract title"
          value={metadata.title}
          onChange={(e) =>
            onMetadataChange({ ...metadata, title: e.target.value })
          }
        />

        <Select
          value={metadata.category}
          onValueChange={(value) =>
            onMetadataChange({ ...metadata, category: value })
          }
        >
          <SelectTrigger className="w-full">
            <SelectValue placeholder="Category" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="Credit Facility">Credit Facility</SelectItem>
            <SelectItem value="Security">Security</SelectItem>
            <SelectItem value="Islamic Finance">Islamic Finance</SelectItem>
            <SelectItem value="Real Estate">Real Estate</SelectItem>
            <SelectItem value="Employment">Employment</SelectItem>
            <SelectItem value="Commercial">Commercial</SelectItem>
            <SelectItem value="Procurement">Procurement</SelectItem>
          </SelectContent>
        </Select>

        <div className="flex flex-wrap gap-2">
        <Button
          variant="outline"
          onClick={onTemplatesClick}
          className="justify-start"
        >
          <ClockCounterClockwiseIcon className="size-4" /> Templates
        </Button>
        <Button
          variant="outline"
          onClick={() => onShowSuggestionsChange(!showSuggestions)}
          aria-pressed={showSuggestions}
        >
          {showSuggestions ? (
            <RobotIcon className="size-4" />
          ) : (
            <BrainIcon className="size-4" />
          )}
          {showSuggestions ? "Hide suggestions" : "Show suggestions"}
        </Button>
        </div>
      </div>
    </div>
  );
}
