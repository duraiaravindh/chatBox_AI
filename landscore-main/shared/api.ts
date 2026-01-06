/**
 * Shared code between client and server
 * Useful to share types between client and server
 * and/or small pure JS functions that can be used on both client and server
 */

/**
 * Example response type for /api/demo
 */
export interface DemoResponse {
  message: string;
}

/**
 * User type
 */
export interface User {
  id: number;
  email: string;
  full_name: string;
  role: string;
  avatar_seed: string;
}

/**
 * Authentication response types
 */
export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegisterRequest {
  email: string;
  password: string;
  full_name?: string;
}

export interface AuthResponse {
  success: boolean;
  message?: string;
  token?: string;
  user?: User;
  error?: string;
}

/**
 * AI Chat types
 */
export interface AIChatRequest {
  message: string;
}

export interface AIChatResponse {
  message: string;
}

/**
 * AI Natural Language Query types
 * These types are used for the natural language → PostGIS query system
 */
export interface AIQueryRequest {
  query: string; // User's natural language query
}

export interface ExecutionTrace {
  user_text: string;
  normalized_text?: string;
  intent: string;
  domain_hint?: string;
  planner_decision: Record<string, any>;
  sql_preview?: string;
  param_count: number;
  row_count: number;
  execution_time_ms: number;
  warnings: string[];
}

export interface AIQueryResponse {
  success: boolean;
  data?: unknown[]; // Raw database rows (dynamic schema)
  explanation?: string; // Optional LLM-generated summary
  error?: string; // User-friendly error message
  query_info?: {
    table: string; // Table name
    column_count: number; // Number of columns
    columns: string[]; // Column names for dynamic rendering
  };
  metadata?: {
    intent: string; // Detected intent (prop_id, aggregate, spatial, select)
    execution_time_ms: number; // Query execution time
  };
  trace?: ExecutionTrace; // DEV-ONLY: execution trace (only when ?debug=true)
}

// Example usage:
// Frontend: 
//   const response = await fetch('/api/ai/query', {
//     method: 'POST',
//     headers: { 'Content-Type': 'application/json' },
//     body: JSON.stringify({ query: 'Show me all cities' } as AIQueryRequest)
//   });
//   const result = await response.json() as AIQueryResponse;
//   if (result.success) {
//     console.log(result.data); // Raw database rows
//     console.log(result.explanation); // Optional summary
//     console.log(result.query_info?.columns); // Dynamic column names
//   }



