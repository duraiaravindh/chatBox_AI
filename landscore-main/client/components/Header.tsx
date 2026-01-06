import { Bell, ChevronDown, LogOut } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "@/contexts/AuthContext";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

interface NavItem {
  label: string;
  href: string;
  isActive?: boolean;
}

export default function Header() {
  const navigate = useNavigate();
  const { user, isAuthenticated, logout } = useAuth();

  const navItems: NavItem[] = [
    { label: "Solutions", href: "/" },
    { label: "Buyer/Seller", href: "/" },
    { label: "Home", href: "/" },
    { label: "Workflow", href: "/", isActive: true },
  ];

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const handleLoginClick = () => {
    navigate("/login");
  };

  return (
    <header className="bg-white border-b border-border">
      <div className="flex items-center justify-between px-4 sm:px-6 py-3 sm:py-4">
        {/* Logo */}
        <Link to="/" className="flex items-center gap-2 flex-shrink-0">
          <div className="w-6 h-6 bg-primary rounded-sm flex items-center justify-center">
            <span className="text-white font-bold text-sm">L</span>
          </div>
          <span className="text-lg sm:text-xl font-bold text-foreground hidden sm:inline">
            Landscore
          </span>
        </Link>

        {/* Navigation - Hidden on mobile */}
        <nav className="hidden md:flex items-center gap-6 lg:gap-8 ml-8">
          {navItems.map((item) => (
            <Link
              key={item.label}
              to={item.href}
              className={`text-sm font-medium transition-colors ${
                item.isActive
                  ? "text-primary border-b-2 border-primary pb-1"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              {item.label}
            </Link>
          ))}
        </nav>

        {/* Right side - Notification and Profile */}
        <div className="flex items-center gap-2 sm:gap-4 ml-auto">
          <button className="p-1 hover:bg-secondary rounded-lg transition-colors">
            <Bell size={18} className="text-foreground" />
          </button>

          {isAuthenticated && user ? (
            // Show user dropdown when logged in
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <div className="hidden sm:flex items-center gap-3 pl-4 border-l border-border cursor-pointer hover:bg-secondary/50 rounded-lg px-2 py-1">
                  <div className="flex items-center gap-2">
                    <img
                      src={`https://api.dicebear.com/7.x/avataaars/svg?seed=${user.avatar_seed}`}
                      alt={user.full_name}
                      className="w-8 h-8 rounded-full"
                    />
                    <div className="text-right hidden lg:block">
                      <p className="text-sm font-medium text-foreground">
                        {user.full_name}
                      </p>
                      <p className="text-xs text-muted-foreground capitalize">{user.role}</p>
                    </div>
                  </div>
                  <ChevronDown
                    size={16}
                    className="text-muted-foreground hidden lg:block"
                  />
                </div>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-48">
                <DropdownMenuItem disabled className="font-medium">
                  {user.email}
                </DropdownMenuItem>
                <DropdownMenuItem onClick={handleLogout} className="text-red-600">
                  <LogOut size={16} className="mr-2" />
                  Logout
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          ) : (
            // Show login button when not logged in
            <button
              onClick={handleLoginClick}
              className="px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90 transition-colors"
            >
              Login
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
