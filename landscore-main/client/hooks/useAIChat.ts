import { useMutation } from "@tanstack/react-query";
import { AIQueryRequest, AIQueryResponse } from "../../shared/api";

/**
 * Format data records into an HTML table.
 * 
 * IMPORTANT: This function is SCHEMA-AGNOSTIC.
 * - Does NOT assume specific column names
 * - Does NOT assume specific row structure
 * - Works with any table returned by the backend
 * 
 * WHY: The backend's planner can return different tables/schemas
 * based on user intent. Frontend must adapt.
 *
 * SAFETY:
 * - All values HTML-escaped implicitly by setting textContent
 * - No hardcoded column names
 * - No assumptions about data types
 */
function formatDataAsTable(data: unknown[], tableInfo?: Record<string, any>): string {
  // Type guard: ensure data is array of objects
  if (!Array.isArray(data) || data.length === 0) {
    return (
      '<div style="padding: 12px; color: #6b7280; font-style: italic;">' +
      "No data to display." +
      "</div>"
    );
  }

  // Show first 3 results in table (limit for UI)
  const displayCount = Math.min(3, data.length);
  const totalCount = data.length;
  
  // Dynamically extract column headers from first record (no hardcoding)
  const firstRecord = data[0];
  
  // Type guard: ensure first record is an object
  if (typeof firstRecord !== "object" || firstRecord === null) {
    return (
      '<div style="padding: 12px; color: #dc2626;">' +
      "Invalid data format." +
      "</div>"
    );
  }

  const columns = Object.keys(firstRecord);
  
  if (columns.length === 0) {
    return (
      '<div style="padding: 12px; color: #6b7280;">' +
      "No columns to display." +
      "</div>"
    );
  }

  // Build HTML table dynamically (no hardcoded structure)
  let html = `<div style="margin: 12px 0; font-size: 13px;">`;
  
  // Header with table info
  const tableName = tableInfo?.table || "results";
  const columnCount = tableInfo?.column_count || columns.length;
  html += (
    `<div style="font-weight: 600; margin-bottom: 8px; color: #1f2937;">` +
    `📊 Found ${totalCount} record(s) from <span style="color: #2563eb;">${escapeHtml(tableName)}</span> ` +
    `(${columnCount} field${columnCount !== 1 ? "s" : ""})` +
    `</div>`
  );
  
  // Table container with horizontal scroll
  html += `<div style="overflow-x: auto; border: 1px solid #e5e7eb; border-radius: 6px;">`;
  html += `<table style="width: 100%; border-collapse: collapse; font-size: 12px;">`;
  
  // Table header (dynamically generated from column names)
  html += `<thead style="background-color: #f3f4f6; border-bottom: 2px solid #e5e7eb;">`;
  html += `<tr>`;
  columns.forEach((col) => {
    const displayCol = escapeHtml(col);
    html += (
      `<th style="padding: 10px 12px; text-align: left; font-weight: 600; ` +
      `color: #374151; border-right: 1px solid #e5e7eb; white-space: nowrap;">` +
      `${displayCol}` +
      `</th>`
    );
  });
  html += `</tr>`;
  html += `</thead>`;
  
  // Table body (dynamically generated rows)
  html += `<tbody>`;
  data.slice(0, displayCount).forEach((record: any, index: number) => {
    const bgColor = index % 2 === 0 ? "#ffffff" : "#f9fafb";
    html += (
      `<tr style="background-color: ${bgColor}; border-bottom: 1px solid #e5e7eb;">` 
    );
    
    columns.forEach((col) => {
      // Safely get value from record
      let value: any = record[col] ?? "-";
      
      // Type conversions and safety
      if (value === null || value === undefined) {
        value = "-";
      } else if (typeof value === "object") {
        // Don't display complex objects
        value = "[Object]";
      } else if (typeof value === "boolean") {
        value = value ? "true" : "false";
      } else {
        value = String(value);
      }
      
      // Truncate long strings for readability
      if (value.length > 50) {
        value = value.substring(0, 47) + "...";
      }
      
      const displayValue = escapeHtml(value);
      html += (
        `<td style="padding: 10px 12px; border-right: 1px solid #e5e7eb; ` +
        `color: #4b5563; word-break: break-word;">` +
        `${displayValue}` +
        `</td>`
      );
    });
    
    html += `</tr>`;
  });
  html += `</tbody>`;
  
  html += `</table>`;
  html += `</div>`;
  
  // Footer info
  if (totalCount > displayCount) {
    html += (
      `<div style="margin-top: 8px; padding: 8px 12px; background-color: #eff6ff; ` +
      `border-left: 3px solid #2563eb; color: #1e40af; font-size: 12px; border-radius: 3px;">` +
      `📌 Showing ${displayCount} of ${totalCount} record${totalCount !== 1 ? "s" : ""}. ` +
      `${totalCount - displayCount} more record${totalCount - displayCount !== 1 ? "s" : ""}` +
      `</div>`
    );
  } else {
    html += (
      `<div style="margin-top: 8px; padding: 8px 12px; background-color: #f0fdf4; ` +
      `border-left: 3px solid #16a34a; color: #15803d; font-size: 12px; border-radius: 3px;">` +
      `✅ Showing all ${totalCount} record${totalCount !== 1 ? "s" : ""}` +
      `</div>`
    );
  }
  
  html += `</div>`;
  
  return html;
}

/**
 * Escape HTML special characters to prevent XSS.
 * 
 * SECURITY: Prevents malicious content in database values from
 * executing JavaScript in the browser.
 */
function escapeHtml(text: string): string {
  const map: Record<string, string> = {
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;",
  };
  return text.replace(/[&<>"']/g, (char) => map[char]);
}

/**
 * Format an optional explanation string for display.
 * 
 * The explanation comes from the backend and provides context
 * about what the query results mean.
 */
function formatExplanation(explanation: string | null | undefined): string {
  if (!explanation) {
    return "";
  }

  return (
    `<div style="margin: 12px 0; padding: 12px; background-color: #fef3c7; ` +
    `border-left: 3px solid #f59e0b; border-radius: 4px; color: #92400e; font-size: 12px;">` +
    `💡 <strong>Summary:</strong> ${escapeHtml(explanation)}` +
    `</div>`
  );
}

const chatRequest = async (
  chatData: AIQueryRequest,
  debug: boolean = false
): Promise<{ message: string; trace?: any }> => {
  // Build query string for debug parameter
  const queryParams = new URLSearchParams();
  if (debug) {
    queryParams.append("debug", "true");
  }

  const response = await fetch(
    `/api/ai/query${queryParams.toString() ? "?" + queryParams.toString() : ""}`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(chatData),
    }
  );

  const result: AIQueryResponse = await response.json();

  if (!response.ok || !result.success) {
    throw new Error(
      result.error || "Failed to process query. Please try again."
    );
  }

  // Build response message
  let message = "";

  // 1. Add optional explanation if available (advisory only)
  if (result.explanation) {
    message += formatExplanation(result.explanation);
  }

  // 2. Add results table (dynamic schema - no hardcoding)
  if (result.data && Array.isArray(result.data) && result.data.length > 0) {
    message += formatDataAsTable(result.data, result.query_info);
  } else {
    // 3. No results
    message += (
      `<div style="padding: 12px; color: #6b7280; text-align: center;">` +
      `No results found for your query. Try asking something different.` +
      `</div>`
    );
  }

  return {
    message,
    trace: result.trace, // DEV-ONLY: execution trace if ?debug=true
  };
};

export const useAIChat = (debug: boolean = false) => {
  return useMutation<{ message: string; trace?: any }, Error, AIQueryRequest>({
    mutationFn: (data) => chatRequest(data, debug),
  });
};

