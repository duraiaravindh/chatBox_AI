import { Send, Paperclip, Plus, X, Edit2, Check, XCircle, ChevronDown } from "lucide-react";
import { useState, useEffect } from "react";
import { useAIChat } from "../hooks/useAIChat";
import { ExecutionTrace } from "../../shared/api";

interface Message {
  id: string;
  type: "user" | "assistant";
  content: string;
  isLoading?: boolean;
  isEditing?: boolean;
  trace?: ExecutionTrace; // DEV-ONLY: execution trace data
}

export default function AIAssistantPanel() {
  const [chats, setChats] = useState<
    { id: string; name: string; messages: Message[] }[]
  >([
    {
      id: "1",
      name: "Chat 1",
      messages: [],
    },
  ]);
  const [inputValue, setInputValue] = useState("");
  const [activeTab, setActiveTab] = useState("Chat 1");
  const [activeView, setActiveView] = useState<
    "Chat 1" | "Zoning Report" | "Flood Risk"
  >("Chat 1");
  const [debugMode, setDebugMode] = useState(false); // DEV-ONLY: enable/disable trace
  const [expandedTraceId, setExpandedTraceId] = useState<string | null>(null); // Track which trace is expanded

  const { mutate: sendMessage, isPending: isSending } = useAIChat(debugMode);

  const currentChat = chats.find((c) => c.name === activeTab);
  const messages = currentChat?.messages || [];

  useEffect(() => {
    setChats((prev) =>
      prev.map((chat) => {
        if (chat.name === activeTab) {
          const newMessages = chat.messages.map((m) =>
            m.isLoading ? { ...m, isLoading: isSending } : m
          );
          return { ...chat, messages: newMessages };
        }
        return chat;
      })
    );
  }, [isSending, activeTab]);

  const addNewChat = () => {
    const newChatId = (chats.length + 1).toString();
    const newChatName = `Chat ${newChatId}`;
    setChats((prev) => [
      ...prev,
      {
        id: newChatId,
        name: newChatName,
        messages: [],
      },
    ]);
    setActiveTab(newChatName);
    setActiveView("Chat 1");
  };

  const deleteChat = (chatName: string) => {
    if (chats.length > 1) {
      const newChats = chats.filter((c) => c.name !== chatName);
      setChats(newChats);
      setActiveTab(newChats[0].name);
    }
  };

  const handleEditMessage = (messageId: string) => {
    setChats((prev) =>
      prev.map((chat) => {
        if (chat.name === activeTab) {
          return {
            ...chat,
            messages: chat.messages.map((m) =>
              m.id === messageId ? { ...m, isEditing: true } : m
            ),
          };
        }
        return chat;
      })
    );
  };

  const handleSaveEdit = (messageId: string, newContent: string) => {
    if (!newContent.trim()) return;

    setChats((prev) =>
      prev.map((chat) => {
        if (chat.name === activeTab) {
          return {
            ...chat,
            messages: chat.messages.map((m) =>
              m.id === messageId
                ? { ...m, content: newContent, isEditing: false }
                : m
            ),
          };
        }
        return chat;
      })
    );

    // Re-send the edited message
    sendMessage(
      { query: newContent },
      {
        onSuccess: (data) => {
          const assistantMessage: Message = {
            id: (Date.now() + 1).toString(),
            type: "assistant",
            content: data.message,
          };
          setChats((prev) =>
            prev.map((chat) => {
              if (chat.name === activeTab) {
                return { ...chat, messages: [...chat.messages, assistantMessage] };
              }
              return chat;
            })
          );
        },
        onError: (error) => {
          const errorMessage: Message = {
            id: (Date.now() + 1).toString(),
            type: "assistant",
            content: error.message || "An error occurred while processing your query.",
          };
          setChats((prev) =>
            prev.map((chat) => {
              if (chat.name === activeTab) {
                const newMessages = chat.messages.filter(m => !m.isLoading);
                return { ...chat, messages: [...newMessages, errorMessage] };
              }
              return chat;
            })
          );
        },
      }
    );
  };

  const handleCancelEdit = (messageId: string) => {
    setChats((prev) =>
      prev.map((chat) => {
        if (chat.name === activeTab) {
          return {
            ...chat,
            messages: chat.messages.map((m) =>
              m.id === messageId ? { ...m, isEditing: false } : m
            ),
          };
        }
        return chat;
      })
    );
  };

  const handleSendMessage = () => {
    if (!inputValue.trim()) return;

    const userMessage: Message = {
      id: Date.now().toString(),
      type: "user",
      content: inputValue,
    };
    
    const loadingMessage: Message = {
      id: (Date.now() + 1).toString(),
      type: "assistant",
      content: "",
      isLoading: true,
    };

    setChats(prev =>
      prev.map(chat =>
        chat.name === activeTab
          ? { ...chat, messages: [...chat.messages, userMessage, loadingMessage] }
          : chat
      )
    );

    sendMessage(
      { query: inputValue },
      {
        onSuccess: (data) => {
          const assistantMessage: Message = {
            id: (Date.now() + 1).toString(),
            type: "assistant",
            content: data.message,
            trace: data.trace, // Include trace if available (DEV-ONLY)
          };
          setChats((prev) =>
            prev.map((chat) => {
              if (chat.name === activeTab) {
                // Replace the loading message with the actual response
                const newMessages = chat.messages.filter(m => !m.isLoading);
                return { ...chat, messages: [...newMessages, assistantMessage] };
              }
              return chat;
            })
          );
        },
        onError: (error) => {
          // Clear loading message and show error in user-friendly format
          const errorMessage: Message = {
            id: (Date.now() + 1).toString(),
            type: "assistant",
            content: (
              `<div style="padding: 12px; background-color: #fee2e2; border: 1px solid #fca5a5; ` +
              `border-radius: 6px; color: #991b1b; font-size: 13px;">` +
              `❌ <strong>Error:</strong> ${escapeHtml(error.message || "An error occurred while processing your query.")}` +
              `</div>`
            ),
          };
          setChats((prev) =>
            prev.map((chat) => {
              if (chat.name === activeTab) {
                // Replace the loading message with the error
                const newMessages = chat.messages.filter(m => !m.isLoading);
                return { ...chat, messages: [...newMessages, errorMessage] };
              }
              return chat;
            })
          );
        },
      }
    );

    setInputValue("");
  };

  const handleKeyPress = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  /**
   * Escape HTML special characters to prevent XSS.
   * Used when displaying error messages and user input.
   */
  const escapeHtml = (text: string): string => {
    const map: Record<string, string> = {
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#039;",
    };
    return text.replace(/[&<>"']/g, (char) => map[char]);
  };

  return (
    <div className="flex flex-col h-full bg-gradient-to-b from-blue-50 to-white">
      {/* Header */}
      <div className="p-4 sm:p-6 border-b border-border bg-white shadow-sm">
        <h2 className="text-lg sm:text-xl font-bold text-foreground">
          AI Analysis Assistant
        </h2>
        <p className="text-xs sm:text-sm text-muted-foreground mt-1">
          Ask me Anything & Analyze & More
        </p>

        {/* Chat Tabs with Add Button */}
        <div className="flex items-center gap-2 mt-4 border-t border-border pt-4 overflow-x-auto pb-2">
          {chats.map((chat) => (
            <div key={chat.id} className="relative group">
              <button
                onClick={() => {
                  setActiveTab(chat.name);
                  setActiveView("Chat 1");
                }}
                className={`px-3 py-1.5 rounded-lg text-sm font-medium transition-all whitespace-nowrap ${
                  activeTab === chat.name
                    ? "bg-primary text-white shadow-md"
                    : "bg-white border border-border text-foreground hover:bg-blue-50"
                }`}
              >
                {chat.name}
              </button>
              {chats.length > 1 && (
                <button
                  onClick={() => deleteChat(chat.name)}
                  className="absolute -top-2 -right-2 bg-red-500 text-white rounded-full p-0.5 opacity-0 group-hover:opacity-100 transition-opacity"
                >
                  <X size={12} />
                </button>
              )}
            </div>
          ))}
        </div>

        {/* Report Tabs */}
        <div className="flex items-center gap-4 mt-3 pt-3 border-t border-border">
          {["Chat 1", "Zoning Report", "Flood Risk"].map((tab) => (
            <button
              key={tab}
              onClick={() => setActiveView(tab as any)}
              className={`text-sm font-medium transition-colors pb-2 border-b-2 ${
                activeView === tab
                  ? "text-primary border-primary"
                  : "text-muted-foreground border-transparent hover:text-foreground"
              }`}
            >
              {tab}
            </button>
          ))}
          <button
            onClick={addNewChat}
            className="flex items-center justify-center px-3 py-1.5 bg-white border-2 border-dashed border-primary text-primary rounded-lg text-sm font-medium hover:bg-blue-50 transition-colors ml-auto"
            title="Add new chat"
          >
            <Plus size={16} />
          </button>
        </div>
      </div>

      {/* Messages Area */}
      {activeView === "Chat 1" && (
        <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-4 bg-gradient-to-b from-blue-50/50 to-white">
          {messages.length === 0 ? (
            <div className="flex items-center justify-center h-full text-center">
              <div>
                <div className="text-4xl mb-2">💬</div>
                <p className="text-muted-foreground text-sm">
                  Start a conversation to analyze the selected area
                </p>
              </div>
            </div>
          ) : (
            messages.map((message) => (
              <div
                key={message.id}
                className={`flex ${
                  message.type === "user" ? "justify-end group" : "justify-start"
                }`}
              >
                <div
                  className={`rounded-xl px-4 py-3 max-w-2xl shadow-sm ${
                    message.type === "user"
                      ? "bg-gradient-to-r from-blue-500 to-blue-600 text-white rounded-tr-none"
                      : "bg-white text-foreground border border-blue-100 rounded-tl-none"
                  }`}
                >
                  {message.isEditing && message.type === "user" ? (
                    <div className="flex gap-2 items-center">
                      <input
                        type="text"
                        defaultValue={message.content}
                        data-message-id={message.id}
                        onKeyPress={(e) => {
                          if (e.key === "Enter") {
                            handleSaveEdit(message.id, (e.target as HTMLInputElement).value);
                          }
                        }}
                        className="flex-1 px-3 py-2 bg-white text-foreground rounded border border-blue-300 text-sm"
                        autoFocus
                      />
                      <button
                        onClick={() => {
                          const input = document.querySelector(
                            `input[data-message-id="${message.id}"]`
                          ) as HTMLInputElement;
                          handleSaveEdit(message.id, input?.value || message.content);
                        }}
                        className="px-2 py-1 bg-green-500 hover:bg-green-600 text-white rounded transition-colors"
                        title="Save changes"
                      >
                        <Check size={16} />
                      </button>
                      <button
                        onClick={() => handleCancelEdit(message.id)}
                        className="px-2 py-1 bg-red-500 hover:bg-red-600 text-white rounded transition-colors"
                        title="Cancel editing"
                      >
                        <XCircle size={16} />
                      </button>
                    </div>
                  ) : (
                    <>
                      {message.type === "user" ? (
                        <div className="flex items-start justify-between gap-3">
                          <p className="text-sm leading-relaxed flex-1">{message.content}</p>
                          <button
                            onClick={() => handleEditMessage(message.id)}
                            className="opacity-0 group-hover:opacity-100 transition-opacity flex-shrink-0 p-1 hover:bg-blue-700 rounded"
                            title="Edit message"
                          >
                            <Edit2 size={16} className="text-white" />
                          </button>
                        </div>
                      ) : (
                        <>
                          <div 
                            className="text-sm leading-relaxed"
                            dangerouslySetInnerHTML={{ __html: message.content }}
                          />
                          {/* DEV-ONLY: Execution Trace Panel */}
                          {message.trace && (
                            <div className="mt-3 pt-3 border-t border-blue-200">
                              <button
                                onClick={() =>
                                  setExpandedTraceId(
                                    expandedTraceId === message.id ? null : message.id
                                  )
                                }
                                className="flex items-center gap-2 text-xs font-medium text-blue-600 hover:text-blue-700 transition-colors"
                              >
                                <ChevronDown
                                  size={14}
                                  style={{
                                    transform:
                                      expandedTraceId === message.id
                                        ? "rotate(0deg)"
                                        : "rotate(-90deg)",
                                    transition: "transform 0.2s",
                                  }}
                                />
                                🔍 Execution Trace (DEV-ONLY)
                              </button>
                              {expandedTraceId === message.id && (
                                <div className="mt-2 p-2 bg-blue-50 rounded text-xs space-y-1 font-mono text-gray-700">
                                  <div>
                                    <span className="font-semibold">Intent:</span>{" "}
                                    {message.trace.intent}
                                  </div>
                                  <div>
                                    <span className="font-semibold">Domain:</span>{" "}
                                    {message.trace.domain_hint || "N/A"}
                                  </div>
                                  <div>
                                    <span className="font-semibold">Rows:</span>{" "}
                                    {message.trace.row_count}
                                  </div>
                                  <div>
                                    <span className="font-semibold">Time:</span>{" "}
                                    {message.trace.execution_time_ms.toFixed(2)}ms
                                  </div>
                                  <div>
                                    <span className="font-semibold">Params:</span>{" "}
                                    {message.trace.param_count}
                                  </div>
                                  {message.trace.sql_preview && (
                                    <div className="mt-1 p-1 bg-gray-100 rounded break-words">
                                      <span className="font-semibold">SQL (masked):</span>
                                      <br />
                                      {message.trace.sql_preview}
                                    </div>
                                  )}
                                  {message.trace.warnings.length > 0 && (
                                    <div className="mt-1 p-1 bg-yellow-100 rounded">
                                      <span className="font-semibold">Warnings:</span>
                                      <ul className="ml-4">
                                        {message.trace.warnings.map((w, i) => (
                                          <li key={i}>• {w}</li>
                                        ))}
                                      </ul>
                                    </div>
                                  )}
                                </div>
                              )}
                            </div>
                          )}
                        </>
                      )}
                      {message.isLoading && (
                        <div className="flex items-center gap-1 mt-2">
                          <span className="text-xs opacity-70">Generating</span>
                          <span className="flex gap-0.5">
                            <span className="w-1 h-1 bg-current rounded-full animate-bounce"></span>
                            <span
                              className="w-1 h-1 bg-current rounded-full animate-bounce"
                              style={{ animationDelay: "0.1s" }}
                            ></span>
                            <span
                              className="w-1 h-1 bg-current rounded-full animate-bounce"
                              style={{ animationDelay: "0.2s" }}
                            ></span>
                          </span>
                        </div>
                      )}
                    </>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* Zoning Report Tab */}
      {activeView === "Zoning Report" && (
        <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-4">
          <div className="bg-gradient-to-br from-purple-50 to-white p-4 rounded-xl border border-purple-100 shadow-sm">
            <h3 className="font-semibold text-purple-900 mb-3 flex items-center gap-2">
              <span className="text-lg">📍</span> Location Analysis
            </h3>
            <p className="text-sm text-purple-700 mb-4">
              Parcel at 123 Main St - R-1 Zone, Single-Family Residential. Low
              flood risk, excellent for development.
            </p>
            <div className="bg-white p-4 rounded-lg border border-purple-100 space-y-2">
              <div className="text-sm text-gray-700">
                <span className="font-semibold text-purple-900">Zoning:</span>{" "}
                R-1 (Single-Family Residential)
              </div>
              <div className="text-sm text-gray-700">
                <span className="font-semibold text-purple-900">Lot Size:</span>{" "}
                0.25 acres
              </div>
              <div className="text-sm text-gray-700">
                <span className="font-semibold text-purple-900">Frontage:</span>{" "}
                50 ft
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Flood Risk Tab */}
      {activeView === "Flood Risk" && (
        <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-4">
          <div className="bg-gradient-to-br from-green-50 to-white p-4 rounded-xl border border-green-100 shadow-sm">
            <h3 className="font-semibold text-green-900 mb-3 flex items-center gap-2">
              <span className="text-lg">🌊</span> Flood Risk Assessment
            </h3>
            <div className="bg-white p-4 rounded-lg border border-green-100 space-y-2">
              <div className="text-sm text-gray-700">
                <span className="font-semibold text-green-900">
                  Flood Zone:
                </span>{" "}
                Zone X (0.2% annual chance)
              </div>
              <div className="text-sm text-gray-700">
                <span className="font-semibold text-green-900">
                  Risk Level:
                </span>{" "}
                <span className="text-green-600 font-bold">Low</span>
              </div>
              <div className="text-sm text-gray-700">
                <span className="font-semibold text-green-900">
                  FEMA Panel:
                </span>{" "}
                06001C0025A
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Input Area */}
      <div className="p-4 sm:p-6 border-t border-border bg-white shadow-lg space-y-2">
        {/* Debug Toggle (DEV-ONLY) */}
        <div className="flex items-center gap-2">
          <input
            type="checkbox"
            id="debug-toggle"
            checked={debugMode}
            onChange={(e) => setDebugMode(e.target.checked)}
            className="w-4 h-4 cursor-pointer"
          />
          <label htmlFor="debug-toggle" className="text-xs text-gray-500 cursor-pointer">
            🔍 Enable execution trace (DEV-ONLY)
          </label>
        </div>

        <div className="flex items-end gap-2 sm:gap-3">
          <button
            className="p-2 hover:bg-blue-50 rounded-lg transition-colors text-foreground flex-shrink-0"
            title="Attach file"
          >
            <Paperclip size={18} />
          </button>

          <div className="flex-1 relative">
            <input
              type="text"
              placeholder="Ask a follow-up question..."
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              onKeyPress={handleKeyPress}
              className="w-full px-3 sm:px-4 py-2 border border-border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary text-sm text-foreground placeholder-muted-foreground transition-all"
            />
          </div>

          <button
            onClick={handleSendMessage}
            className="p-2 bg-gradient-to-r from-blue-500 to-blue-600 hover:from-blue-600 hover:to-blue-700 rounded-lg transition-all text-white flex-shrink-0 shadow-md"
            title="Send message"
          >
            <Send size={18} />
          </button>
        </div>
      </div>
    </div>
  );
}
