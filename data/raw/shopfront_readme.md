# Shopfront Web Application

Shopfront is an e-commerce frontend built with Next.js 14 and React 18. Styling uses Tailwind CSS 3.3, and state management is handled by Redux Toolkit 1.9. The backend API is written in Go 1.21 using the Gin framework and stores data in MongoDB 7.0.

## Getting Started

Make sure Node.js 20 and npm 10 are installed. Clone the repository and run npm install, then start the development server with npm run dev. The application requires TypeScript 5.2 and is tested with Jest 29 and Playwright 1.40.

## Environment Variables

Create a .env.local file and define:

- NEXT_PUBLIC_API_URL=http://localhost:4000
- MONGODB_URI=mongodb://localhost:27017/shopfront
- STRIPE_SECRET_KEY=sk_test_xxx
- JWT_EXPIRY=3600

## Deployment

The production image is built with Docker and deployed to AWS using Terraform 1.6. The CI pipeline runs on GitHub Actions and uses ESLint 8.52 for linting. Shopfront depends on Prisma 5.5 for database migrations, and Prisma requires Node.js 16.13 or newer.

## Known Issues

- "Error: Hydration failed because the initial UI does not match what was rendered on the server" appears when browser extensions modify the DOM.
- Running npm run build on Node.js 16 fails with "SyntaxError: Unexpected token '??='".
- TypeError: Cannot read properties of undefined (reading 'map') occurs when the products endpoint returns an empty payload.
