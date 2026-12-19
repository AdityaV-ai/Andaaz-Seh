import { createBrowserRouter } from "react-router";

import { AppShell } from "./components/AppShell";
import { BookPage } from "./features/book/BookPage";
import { CommunityPage } from "./features/community/CommunityPage";
import { CookMode } from "./features/cook/CookMode";
import { HomePage } from "./features/home/HomePage";
import { NewRecipePage } from "./features/new/NewRecipePage";
import { NotFoundPage } from "./features/NotFoundPage";
import { RecipePage } from "./features/recipe/RecipePage";

export const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { index: true, element: <HomePage /> },
      { path: "new", element: <NewRecipePage /> },
      { path: "book", element: <BookPage /> },
      { path: "community", element: <CommunityPage /> },
      { path: "r/:id", element: <RecipePage /> },
      { path: "r/:id/cook", element: <CookMode /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]);
