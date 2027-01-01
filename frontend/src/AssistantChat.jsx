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
      <ThreadPrimitive.Root className="flex flex-col gap-4">
        <ThreadPrimitive.Viewport className="flex flex-col gap-4">
          <ThreadPrimitive.Messages
            components={{
              UserMessage: () => (
                <MessagePrimitive.Root className="flex justify-end mb-6">
                  <MessagePrimitive.Content className="max-w-full px-4 py-3 border border-[rgba(96,165,250,0.28)] rounded-[14px_14px_4px_14px] bg-[#1a2942] text-ink text-[0.9375rem] leading-[1.55] [overflow-wrap:break-word] whitespace-pre-wrap [[data-theme=light]_&]:border-[rgba(37,99,235,0.2)] [[data-theme=light]_&]:bg-[#e8f0ff]" />
                </MessagePrimitive.Root>
              ),
              AssistantMessage: () => (
                <MessagePrimitive.Root className="mb-8">
                  <div className="flex items-center gap-2.5 mb-2">
                    <strong className="text-ink font-sans text-sm font-semibold">Datalyst</strong>
                  </div>
                  <MessagePrimitive.Content className="max-w-[68ch] text-ink text-base leading-[1.65] [overflow-wrap:break-word]" />
                </MessagePrimitive.Root>
              ),
            }}
          />
        </ThreadPrimitive.Viewport>
      </ThreadPrimitive.Root>
    </AssistantRuntimeProvider>
  );
}
