import {
  AssistantRuntimeProvider,
  MessagePrimitive,
  ThreadPrimitive,
  useLocalRuntime,
} from "@assistant-ui/react";

export default function AssistantChat({ messages }) {
  const runtime = useLocalRuntime(
    {
      async run() {
        return { content: [] };
      },
    },
    {
      initialMessages: messages.map((message, index) => ({
        id: `${index}-${message.role}`,
        role: message.role,
        content: message.content || "",
      })),
    },
  );

  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ThreadPrimitive.Root className="aui-thread">
        <ThreadPrimitive.Viewport className="aui-viewport">
          <ThreadPrimitive.Messages
            components={{
              UserMessage: () => (
                <MessagePrimitive.Root className="user-row">
                  <MessagePrimitive.Content className="user-bubble" />
                </MessagePrimitive.Root>
              ),
              AssistantMessage: () => (
                <MessagePrimitive.Root className="assistant-message">
                  <div className="assistant-head"><strong>Datalyst</strong></div>
                  <MessagePrimitive.Content className="assistant-answer" />
                </MessagePrimitive.Root>
              ),
            }}
          />
        </ThreadPrimitive.Viewport>
      </ThreadPrimitive.Root>
    </AssistantRuntimeProvider>
  );
}
