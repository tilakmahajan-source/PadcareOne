"""Odoo-style view arches for Onboarding (Legal -> CS -> Finance -> Completed)."""

VIEWS = {}

VIEWS["padcare.onboarding"] = {
    "list": """<list string="Onboardings" search_field="name" default_order="id desc">
  <field name="name" widget="badge"/>
  <field name="customer_id"/>
  <field name="sale_order_id"/>
  <field name="stage" widget="badge"/>
  <field name="legal_approved" widget="boolean"/>
  <field name="cs_approved" widget="boolean"/>
  <field name="fin_approved" widget="boolean"/>
  <field name="completed_on"/>
</list>""",
    "form": """<form string="Onboarding" create_label="New Onboarding">
  <header>
    <field name="stage" widget="statusbar" statusbar_visible="legal,cs,finance,done"/>
  </header>
  <sheet>
    <div class="oe_title">
      <h1><field name="name" readonly="1"/></h1>
    </div>
    <div class="oe_button_box">
      <pc-stat model="padcare.customer" field="id" string="Customer" icon="🏢"/>
      <pc-stat model="padcare.sale.order" field="id" string="Sales Order" icon="🛒"/>
      <pc-stat model="padcare.agreement" field="onboarding_id" string="Agreements" icon="📄"/>
    </div>
    <pc-stage-banner/>
    <group>
      <group string="Onboarding">
        <field name="customer_id" readonly="1"/>
        <field name="sale_order_id" readonly="1"/>
        <field name="stage" readonly="1"/>
        <field name="legal_agreement_id" readonly="1" invisible="!legal_agreement_id"/>
      </group>
    </group>
    <notebook>
      <page string="Legal" name="legal" groups="padcareone.group_onboarding,padcareone.group_legal">
        <group>
          <group string="Agreement Path">
            <field name="legal_agreement_mode" readonly="stage != 'legal' || legal_approved"/>
            <field name="legal_existing_agreement_id" readonly="stage != 'legal' || legal_approved" invisible="legal_agreement_mode != 'existing' &amp;&amp; legal_agreement_mode != 'amendment'"/>
            <field name="legal_amendment_scope" readonly="stage != 'legal' || legal_approved" invisible="legal_agreement_mode != 'amendment'" placeholder="Describe the amendment scope"/>
            <field name="legal_new_agreement_title" readonly="stage != 'legal' || legal_approved" invisible="legal_agreement_mode != 'new'" placeholder="Title of the new master agreement"/>
          </group>
          <group string="Contract &amp; Execution">
            <field name="legal_contract_start" readonly="stage != 'legal' || legal_approved"/>
            <field name="legal_contract_end" readonly="stage != 'legal' || legal_approved"/>
            <field name="legal_poc_name" readonly="stage != 'legal' || legal_approved" placeholder="Legal POC name"/>
            <field name="legal_poc_email" readonly="stage != 'legal' || legal_approved" placeholder="legal@customer.example"/>
            <field name="legal_execution_date" readonly="stage != 'legal' || legal_approved"/>
            <field name="legal_tat" readonly="stage != 'legal' || legal_approved"/>
          </group>
        </group>
        <group>
          <group string="Applicable Sites">
            <pc-sites readonly="stage != 'legal' || legal_approved"/>
          </group>
          <group string="Remarks">
            <field name="legal_remarks" readonly="stage != 'legal' || legal_approved" placeholder="Legal notes / remarks"/>
          </group>
        </group>
        <pc-attachments res_field="legal_doc" label="Legal Documents" kinds="Agreement / Scope|GST Certificate|PAN Card|Other Legal Document" readonly="stage != 'legal' || legal_approved"/>
        <pc-exception stage="legal"/>
        <pc-approval stage="legal"/>
      </page>
      <page string="CS Team" name="cs" groups="padcareone.group_onboarding,padcareone.group_cs">
        <pc-note type="warn">Hard gate: Finance POC (name + valid email) and Finance POC verification can never be waived by a CEO exception.</pc-note>
        <pc-site-details readonly="stage != 'cs' || cs_approved"/>
        <group>
          <group string="Verification">
            <field name="cs_customer_verified" readonly="stage != 'cs' || cs_approved"/>
            <field name="cs_onboarding_poc_verified" readonly="stage != 'cs' || cs_approved"/>
            <field name="cs_finance_poc_verified" readonly="stage != 'cs' || cs_approved"/>
          </group>
          <group string="Key Account &amp; Finance POCs">
            <field name="cs_kam_name" readonly="stage != 'cs' || cs_approved" placeholder="KAM POC name"/>
            <field name="cs_kam_email" readonly="stage != 'cs' || cs_approved" placeholder="kam@padcareone.example"/>
            <field name="cs_finance_poc_name" readonly="stage != 'cs' || cs_approved" placeholder="Finance POC name"/>
            <field name="cs_finance_poc_email" readonly="stage != 'cs' || cs_approved" placeholder="finance@padcareone.example"/>
          </group>
        </group>
        <group>
          <group string="Invoice Preferences">
            <field name="cs_submission_type" readonly="stage != 'cs' || cs_approved"/>
            <field name="cs_billing_type" readonly="stage != 'cs' || cs_approved"/>
            <field name="cs_invoice_email" readonly="stage != 'cs' || cs_approved" placeholder="invoice@customer.example"/>
            <field name="cs_installation_plan" readonly="stage != 'cs' || cs_approved"/>
            <field name="cs_onboarding_date" readonly="stage != 'cs' || cs_approved"/>
            <field name="cs_onboarding_mode" readonly="stage != 'cs' || cs_approved"/>
          </group>
          <group string="Service &amp; Custom Requirements">
            <field name="cs_service_requirements" readonly="stage != 'cs' || cs_approved" placeholder="Client-specific service requirements"/>
            <field name="cs_custom_requirements" readonly="stage != 'cs' || cs_approved" placeholder="Custom product requirements"/>
          </group>
        </group>
        <group>
          <group string="Review">
            <field name="cs_review_confirmed" readonly="stage != 'cs' || cs_approved"/>
            <field name="cs_tat" readonly="stage != 'cs' || cs_approved"/>
            <field name="cs_proof_uploaded" readonly="1"/>
            <field name="cs_notes" readonly="stage != 'cs' || cs_approved" placeholder="CS notes"/>
          </group>
          <group string="Sync">
            <field name="zoho_cs_synced" readonly="1"/>
          </group>
        </group>
        <pc-attachments res_field="cs_proof" label="Proof of Onboarding" kinds="Proof_of_Onboarding" readonly="stage != 'cs' || cs_approved"/>
        <pc-exception stage="cs"/>
        <pc-approval stage="cs"/>
      </page>
      <page string="Finance Team" name="finance" groups="padcareone.group_onboarding,padcareone.group_finance">
        <group>
          <group string="POC &amp; Billing Verification">
            <field name="fin_initial_pocs_verified" readonly="stage != 'finance' || fin_approved"/>
            <field name="fin_finance_poc_name" readonly="stage != 'finance' || fin_approved" placeholder="Finance POC name"/>
            <field name="fin_finance_poc_email" readonly="stage != 'finance' || fin_approved" placeholder="finance@padcareone.example"/>
            <field name="fin_billing_verified" readonly="stage != 'finance' || fin_approved"/>
          </group>
          <group string="Tax Compliance">
            <field name="fin_gstin" readonly="stage != 'finance' || fin_approved" placeholder="15-character GSTIN"/>
            <field name="fin_pan" readonly="stage != 'finance' || fin_approved" placeholder="e.g. AABCN1234F"/>
            <field name="fin_invoice_readiness" readonly="stage != 'finance' || fin_approved"/>
            <field name="fin_tax_remarks" readonly="stage != 'finance' || fin_approved" placeholder="Tax compliance remarks"/>
          </group>
        </group>
        <group>
          <group string="Finance Review">
            <field name="fin_invoice_doc_uploaded" readonly="1"/>
            <field name="fin_gst_cert_uploaded" readonly="1"/>
            <field name="fin_pan_uploaded" readonly="1"/>
            <field name="fin_tat" readonly="stage != 'finance' || fin_approved"/>
            <field name="fin_remarks" readonly="stage != 'finance' || fin_approved" placeholder="Finance remarks"/>
          </group>
        </group>
        <pc-attachments res_field="fin_invoice_doc" label="Invoice Submission Document" kinds="Invoice_Submission_Doc" readonly="stage != 'finance' || fin_approved"/>
        <pc-attachments res_field="fin_gst_doc" label="GST Certificate" kinds="GST_Certificate" readonly="stage != 'finance' || fin_approved"/>
        <pc-attachments res_field="fin_pan_doc" label="PAN Card" kinds="PAN_Card" readonly="stage != 'finance' || fin_approved"/>
        <pc-exception stage="finance"/>
        <pc-approval stage="finance"/>
      </page>
      <page string="Completion" name="completion">
        <pc-completion/>
        <group>
          <group string="Approval Trail">
            <field name="legal_approved" readonly="1"/>
            <field name="legal_approved_by_id" readonly="1"/>
            <field name="legal_approved_on" readonly="1"/>
            <field name="zoho_agreement_synced" readonly="1"/>
            <field name="cs_approved" readonly="1"/>
            <field name="cs_approved_by_id" readonly="1"/>
            <field name="cs_approved_on" readonly="1"/>
          </group>
          <group string=" ">
            <field name="fin_approved" readonly="1"/>
            <field name="fin_approved_by_id" readonly="1"/>
            <field name="fin_approved_on" readonly="1"/>
            <field name="completed_on" readonly="1"/>
            <field name="zoho_finance_synced" readonly="1"/>
            <field name="zoho_completion_synced" readonly="1"/>
          </group>
        </group>
      </page>
    </notebook>
  </sheet>
  <chatter/>
</form>""",
}
