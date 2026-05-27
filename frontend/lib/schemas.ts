/**
 * Zod schemas — single source of truth for API request/response shapes.
 *
 * Pattern:
 *   - Define each shape as a `z.object({...})`
 *   - Export `type X = z.infer<typeof XSchema>` next to it so consumers
 *     get end-to-end type safety with zero hand-written interfaces
 *   - Re-use enums (`ContactStatusSchema`, `MessageStatusSchema`, ...)
 *     across create/update/response shapes so changing one value
 *     updates everywhere
 *
 * These schemas mirror the backend Pydantic models in
 * ``backend/models/*.py``. When you change a field on the backend,
 * update the matching schema here in the same change.
 */
import { z } from 'zod'

// ---------------------------------------------------------------------------
// Common envelope — backend wraps most responses in {success, data}
// ---------------------------------------------------------------------------
export const ApiEnvelope = <T extends z.ZodTypeAny>(data: T) =>
  z.object({
    success: z.boolean().optional().default(true),
    data: data,
  })

// ---------------------------------------------------------------------------
// Enums
// ---------------------------------------------------------------------------
export const ContactStatusSchema = z.enum([
  'discovered',
  'to_contact',
  'contacted',
  'responded',
  'in_conversation',
  'converted',
  'inactive',
])
export type ContactStatus = z.infer<typeof ContactStatusSchema>

export const ContactTypeSchema = z.enum([
  'career',
  'researcher',
  'beta_user',
  'partnership',
  'validation',
])
export type ContactType = z.infer<typeof ContactTypeSchema>

export const MessageStatusSchema = z.enum([
  'draft',
  'approved',
  'scheduled',
  'sent',
  'opened',
  'replied',
  'rejected',
  'failed',
])
export type MessageStatus = z.infer<typeof MessageStatusSchema>

export const PlatformSchema = z.enum(['linkedin', 'email', 'twitter'])
export type Platform = z.infer<typeof PlatformSchema>

export const OpportunityStatusSchema = z.enum([
  'discovered',
  'reviewed',
  'pursuing',
  'applied',
  'interviewing',
  'rejected',
  'won',
])
export type OpportunityStatus = z.infer<typeof OpportunityStatusSchema>

export const OpportunityTypeSchema = z.enum([
  'job',
  'internship',
  'research',
  'partnership',
  'beta',
])
export type OpportunityType = z.infer<typeof OpportunityTypeSchema>

export const CampaignStatusSchema = z.enum(['active', 'paused', 'completed'])
export type CampaignStatus = z.infer<typeof CampaignStatusSchema>

// ---------------------------------------------------------------------------
// Contacts
// ---------------------------------------------------------------------------
export const ContactSchema = z.object({
  id: z.string().uuid().optional(),
  user_id: z.string().uuid().optional(),
  name: z.string().min(1, 'Name is required'),
  email: z.string().email().nullable().optional(),
  linkedin_url: z.string().url().nullable().optional(),
  twitter_handle: z.string().nullable().optional(),
  github_username: z.string().nullable().optional(),
  company: z.string().nullable().optional(),
  title: z.string().nullable().optional(),
  tags: z.array(z.string()).optional().default([]),
  source: z.string().nullable().optional(),
  contact_type: ContactTypeSchema.optional().default('career'),
  status: ContactStatusSchema.optional().default('discovered'),
  quality_score: z.number().int().min(1).max(10).optional().default(5),
  metadata: z.record(z.unknown()).optional().default({}),
  created_at: z.string().nullable().optional(),
  last_contacted_at: z.string().nullable().optional(),
})
export type Contact = z.infer<typeof ContactSchema>

export const ContactCreateSchema = ContactSchema.omit({
  id: true,
  user_id: true,
  created_at: true,
  last_contacted_at: true,
})
export type ContactCreate = z.infer<typeof ContactCreateSchema>

export const ContactUpdateSchema = ContactCreateSchema.partial()
export type ContactUpdate = z.infer<typeof ContactUpdateSchema>

export const ContactListResponseSchema = z.object({
  contacts: z.array(ContactSchema),
  count: z.number().int().nonnegative(),
})
export type ContactListResponse = z.infer<typeof ContactListResponseSchema>

export const PipelineSummarySchema = z.record(ContactStatusSchema, z.number().int().nonnegative())
export type PipelineSummary = z.infer<typeof PipelineSummarySchema>

// ---------------------------------------------------------------------------
// Messages
// ---------------------------------------------------------------------------
export const MessageSchema = z.object({
  id: z.string().uuid().optional(),
  user_id: z.string().uuid().optional(),
  contact_id: z.string().uuid().nullable().optional(),
  campaign_id: z.string().uuid().nullable().optional(),
  platform: PlatformSchema,
  subject: z.string().nullable().optional(),
  body: z.string(),
  personalization_score: z.number().int().min(0).max(100).optional().default(0),
  status: MessageStatusSchema.optional().default('draft'),
  sent_at: z.string().nullable().optional(),
  opened_at: z.string().nullable().optional(),
  replied_at: z.string().nullable().optional(),
  reply_content: z.string().nullable().optional(),
  sentiment: z.string().nullable().optional(),
  metadata: z.record(z.unknown()).optional().default({}),
  created_at: z.string().nullable().optional(),
})
export type Message = z.infer<typeof MessageSchema>

export const MessageCreateSchema = MessageSchema.omit({
  id: true,
  user_id: true,
  sent_at: true,
  opened_at: true,
  replied_at: true,
  reply_content: true,
  sentiment: true,
  created_at: true,
})
export type MessageCreate = z.infer<typeof MessageCreateSchema>

export const MessageUpdateSchema = z
  .object({
    subject: z.string(),
    body: z.string(),
    status: MessageStatusSchema,
    personalization_score: z.number().int().min(0).max(100),
    metadata: z.record(z.unknown()),
  })
  .partial()
export type MessageUpdate = z.infer<typeof MessageUpdateSchema>

export const MessageDraftSchema = z.object({
  id: z.string().uuid(),
  contact: z
    .object({
      id: z.string().uuid().nullable().optional(),
      name: z.string().nullable().optional(),
      title: z.string().nullable().optional(),
      company: z.string().nullable().optional(),
      linkedin_url: z.string().url().nullable().optional(),
      email: z.string().email().nullable().optional(),
    })
    .nullable()
    .optional(),
  message: z.object({
    subject: z.string().nullable().optional(),
    body: z.string().nullable().optional(),
    preview: z.string().nullable().optional(),
  }),
  quality_score: z.number().int().min(0).max(100).optional().default(0),
  personalization_score: z.number().int().min(0).max(100).optional().default(0),
  generated_at: z.string().nullable().optional(),
  status: MessageStatusSchema,
})
export type MessageDraft = z.infer<typeof MessageDraftSchema>

export const PendingMessagesResponseSchema = z.object({
  drafts: z.array(MessageDraftSchema),
  total: z.number().int().nonnegative(),
  has_more: z.boolean(),
})
export type PendingMessagesResponse = z.infer<typeof PendingMessagesResponseSchema>

export const ApproveRequestSchema = z.object({
  schedule: z.string().optional().default('immediate'),
  edits: z
    .object({
      subject: z.string().optional(),
      body: z.string().optional(),
    })
    .optional(),
})
export type ApproveRequest = z.infer<typeof ApproveRequestSchema>

export const RejectRequestSchema = z.object({
  reason: z.string().optional(),
  feedback: z.string().optional(),
})
export type RejectRequest = z.infer<typeof RejectRequestSchema>

// ---------------------------------------------------------------------------
// Opportunities
// ---------------------------------------------------------------------------
export const OpportunitySchema = z.object({
  id: z.string().uuid().optional(),
  user_id: z.string().uuid().optional(),
  title: z.string(),
  company: z.string().nullable().optional(),
  url: z.string().url().nullable().optional(),
  opportunity_type: OpportunityTypeSchema,
  description: z.string().nullable().optional(),
  requirements: z.array(z.string()).optional().default([]),
  match_score: z.number().int().min(0).max(100).optional().default(0),
  status: OpportunityStatusSchema.optional().default('discovered'),
  source: z.string().nullable().optional(),
  discovered_at: z.string().nullable().optional(),
  deadline: z.string().nullable().optional(),
  metadata: z.record(z.unknown()).optional().default({}),
})
export type Opportunity = z.infer<typeof OpportunitySchema>

export const OpportunityCreateSchema = OpportunitySchema.omit({
  id: true,
  user_id: true,
  discovered_at: true,
})
export type OpportunityCreate = z.infer<typeof OpportunityCreateSchema>

export const OpportunityUpdateSchema = OpportunityCreateSchema.partial()
export type OpportunityUpdate = z.infer<typeof OpportunityUpdateSchema>

export const OpportunityListResponseSchema = z.object({
  opportunities: z.array(OpportunitySchema),
  count: z.number().int().nonnegative().optional(),
})
export type OpportunityListResponse = z.infer<typeof OpportunityListResponseSchema>

// ---------------------------------------------------------------------------
// Campaigns
// ---------------------------------------------------------------------------
export const CampaignSchema = z.object({
  id: z.string().uuid().optional(),
  user_id: z.string().uuid().optional(),
  name: z.string().min(1),
  campaign_type: z.string(),
  target_persona: z.string().nullable().optional(),
  status: CampaignStatusSchema.optional().default('active'),
  metadata: z.record(z.unknown()).optional().default({}),
  created_at: z.string().nullable().optional(),
})
export type Campaign = z.infer<typeof CampaignSchema>

export const CampaignCreateSchema = CampaignSchema.omit({
  id: true,
  user_id: true,
  created_at: true,
})
export type CampaignCreate = z.infer<typeof CampaignCreateSchema>

export const CampaignUpdateSchema = CampaignCreateSchema.partial()
export type CampaignUpdate = z.infer<typeof CampaignUpdateSchema>

export const CampaignMetricsSchema = z.object({
  campaign_id: z.string().uuid(),
  total_sent: z.number().int().nonnegative(),
  total_opened: z.number().int().nonnegative(),
  total_replied: z.number().int().nonnegative(),
  open_rate: z.number(),
  response_rate: z.number(),
  avg_personalization_score: z.number(),
})
export type CampaignMetrics = z.infer<typeof CampaignMetricsSchema>

// ---------------------------------------------------------------------------
// Analytics
// ---------------------------------------------------------------------------
export const DashboardSummarySchema = z.object({
  period_days: z.number().int().positive(),
  outreach: z.object({
    messages_sent: z.number().int().nonnegative(),
    response_rate: z.number(),
    avg_personalization: z.number(),
  }),
  pipeline: z.object({
    total_contacts: z.number().int().nonnegative(),
    conversion_rate: z.number(),
    by_status: z.record(z.string(), z.number().int().nonnegative()),
  }),
  network: z.object({
    health_score: z.number(),
    total_contacts: z.number().int().nonnegative(),
  }),
  skill_gaps: z.object({
    gaps_identified: z.number().int().nonnegative(),
    top_gap: z.string().nullable().optional(),
  }),
})
export type DashboardSummary = z.infer<typeof DashboardSummarySchema>

// ---------------------------------------------------------------------------
// System status
// ---------------------------------------------------------------------------
export const SystemStatusSchema = z.object({
  status: z.string(),
  pending_messages: z.number().int().nonnegative(),
  messages_sent_today: z.number().int().nonnegative(),
  daily_limit: z.number().int().nonnegative(),
  health: z.object({
    database: z.string(),
    queue: z.string(),
    ai_service: z.string(),
  }),
})
export type SystemStatus = z.infer<typeof SystemStatusSchema>

// ---------------------------------------------------------------------------
// Account / sessions (Phase 3 multi-device UI)
// ---------------------------------------------------------------------------
export const SessionInfoSchema = z.object({
  id: z.string(),
  user_agent: z.string().nullable().optional(),
  ip: z.string().nullable().optional(),
  created_at: z.string(),
  not_after: z.string().nullable().optional(),
  refreshed_at: z.string().nullable().optional(),
  current: z.boolean().optional().default(false),
})
export type SessionInfo = z.infer<typeof SessionInfoSchema>

export const SessionsListResponseSchema = z.object({
  sessions: z.array(SessionInfoSchema),
})
export type SessionsListResponse = z.infer<typeof SessionsListResponseSchema>

// ---------------------------------------------------------------------------
// Onboarding
// ---------------------------------------------------------------------------
export const ResumeUploadResponseSchema = z.object({
  upload_id: z.string().uuid(),
  status: z.string(),
})
export type ResumeUploadResponse = z.infer<typeof ResumeUploadResponseSchema>

export const ResumeStatusResponseSchema = z.object({
  status: z.string(),
  extracted_data: z.unknown().nullable().optional(),
})
export type ResumeStatusResponse = z.infer<typeof ResumeStatusResponseSchema>

export const ObjectivesRequestSchema = z.object({
  target_roles: z.array(z.string()),
  target_companies: z.array(z.string()),
  locations: z.array(z.string()),
  exclusions: z
    .object({
      companies: z.array(z.string()).optional(),
      keywords: z.array(z.string()).optional(),
    })
    .optional(),
})
export type ObjectivesRequest = z.infer<typeof ObjectivesRequestSchema>
