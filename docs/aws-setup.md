# One-time AWS setup

This lets GitHub Actions deploy and destroy the bot **without storing AWS keys** in GitHub.
Do this once per AWS account. Replace `ACCOUNT_ID`, `REGION`, `YOUR_USERNAME`, `YOUR_REPO`
and `YOUR_BUCKET` with your own values.

## 1. Create an S3 bucket

S3 → **Create bucket**: any globally unique name, same region you will deploy to, default
settings (block all public access stays on). SAM uploads `package.zip` here.

Put the name in the GitHub variable `SAM_BUCKET`.

## 2. Add GitHub as an identity provider

IAM → **Identity providers → Add provider**

- Provider type: **OpenID Connect**
- Provider URL: `https://token.actions.githubusercontent.com`
- Audience: `sts.amazonaws.com`

## 3. Create the IAM role GitHub will use

IAM → **Roles → Create role → Web identity**, pick the provider above and audience
`sts.amazonaws.com`. Name it for example `github-expense-bot-deploy`.

Open the role's **Trust relationships** and use this policy. It only lets *your repo's
`main` branch* assume the role:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::ACCOUNT_ID:oidc-provider/token.actions.githubusercontent.com"
      },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringEquals": {
          "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
          "token.actions.githubusercontent.com:sub": "repo:YOUR_USERNAME/YOUR_REPO:ref:refs/heads/main"
        }
      }
    }
  ]
}
```

Usernames and repo names are case-sensitive.

## 4. Attach the permissions policy

Add this as an inline policy on the role. It is limited to resources named
`expense-bot-stack-*` (the stack name used by the workflow):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "cloudformation:CreateChangeSet",
        "cloudformation:ExecuteChangeSet",
        "cloudformation:DescribeChangeSet",
        "cloudformation:DeleteChangeSet",
        "cloudformation:DescribeStacks",
        "cloudformation:DescribeStackEvents",
        "cloudformation:GetTemplate",
        "cloudformation:GetTemplateSummary",
        "cloudformation:DeleteStack"
      ],
      "Resource": [
        "arn:aws:cloudformation:REGION:ACCOUNT_ID:stack/expense-bot-stack/*",
        "arn:aws:cloudformation:REGION:aws:transform/Serverless-2016-10-31"
      ]
    },
    {
      "Effect": "Allow",
      "Action": "lambda:*",
      "Resource": "arn:aws:lambda:REGION:ACCOUNT_ID:function:expense-bot-stack-*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "iam:CreateRole",
        "iam:DeleteRole",
        "iam:GetRole",
        "iam:PassRole",
        "iam:AttachRolePolicy",
        "iam:DetachRolePolicy",
        "iam:TagRole",
        "iam:UntagRole"
      ],
      "Resource": "arn:aws:iam::ACCOUNT_ID:role/expense-bot-stack-*"
    },
    {
      "Effect": "Allow",
      "Action": ["s3:PutObject", "s3:GetObject"],
      "Resource": "arn:aws:s3:::YOUR_BUCKET/*"
    }
  ]
}
```

If a deploy fails with `AccessDenied`, the error message names the missing action. Add
it to this policy and run the workflow again.

Copy the role's **ARN** into the GitHub secret `AWS_ROLE_ARN`.

## 5. Recommended safety nets

- Create an **AWS Budget** with an email alert (Billing → Budgets).
- Keep the trust policy locked to your repo and branch. The role can create IAM roles
  for the function, so never loosen the `sub` condition.
